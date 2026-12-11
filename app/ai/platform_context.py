"""Controlled Breneo platform data retrieval for personalized AI guidance."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from django.db.models import Q

from app.models import (
    Course,
    Education,
    Job,
    Profession,
    ProfessionOfUser,
    SavedCourse,
    SavedJob,
    SkillScore,
    SkillTestResult,
    UserIndustryProfile,
    UserProfile,
    UserProgress,
    UserResume,
    UserSkill,
    WorkExperience,
)

_TOKEN_RE = re.compile(r"[\w\u10A0-\u10FF]{2,}", re.U)


def _extract_bilingual_text(value) -> str:
    """Return a clean string from a BilingualText dict or plain string."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        ka = str(value.get("ka") or value.get("name_ka") or "").strip()
        en = str(value.get("en") or value.get("name_en") or "").strip()
        if ka and en and ka != en:
            return f"{ka} ({en})"
        return ka or en
    return ""


def _format_date_range(start_date, end_date, is_current: bool) -> str:
    start_str = start_date.strftime("%Y-%m") if start_date else ""
    if is_current:
        end_str = "Present"
    elif end_date:
        end_str = end_date.strftime("%Y-%m")
    else:
        end_str = ""
    if start_str and end_str:
        return f"{start_str} – {end_str}"
    return start_str or end_str


@dataclass
class PlatformContextResult:
    """Formatted platform context and referenced entities."""

    context_text: str = ""
    sources: list[dict] = field(default_factory=list)


class PlatformContextService:
    """Reads authorized user profile, jobs, courses, and professions from Breneo DB."""

    def build_context(self, user, query: str) -> PlatformContextResult:
        if not user or not getattr(user, "is_authenticated", False):
            return PlatformContextResult()

        sections: list[str] = []
        sources: list[dict] = []

        # Always load the authenticated user's own structured profile fresh from DB
        # so every turn reflects the latest profile state without duplicating it in chat history.
        profile_text = self._get_user_profile_summary(user)
        if profile_text:
            sections.append(profile_text)
            sources.append({"type": "user_profile", "label": "Breneo User Profile & Assessments"})

        tokens = [t.lower() for t in _TOKEN_RE.findall(query or "")][:8]
        user_skill_names = list(
            UserSkill.objects.filter(user=user)
            .select_related("skill")
            .values_list("skill__name", flat=True)[:10]
        )

        # Retrieve matching Jobs
        jobs_text, job_sources = self._get_matching_jobs(tokens, user_skill_names)
        if jobs_text:
            sections.append(jobs_text)
            sources.extend(job_sources)

        # Retrieve matching Courses
        courses_text, course_sources = self._get_matching_courses(tokens, user_skill_names)
        if courses_text:
            sections.append(courses_text)
            sources.extend(course_sources)

        # Retrieve matching Professions
        prof_text, prof_sources = self._get_matching_professions(tokens)
        if prof_text:
            sections.append(prof_text)
            sources.extend(prof_sources)

        return PlatformContextResult(
            context_text="\n\n".join(sections),
            sources=sources,
        )

    @staticmethod
    def _get_user_profile_summary(user) -> str:
        lines: list[str] = []
        missing_sections: list[str] = []

        full_name = (user.get_full_name() or "").strip()
        if full_name:
            lines.append(f"Name: {full_name}")
        else:
            missing_sections.append("Name")

        try:
            profile = user.profile
            loc_parts = [p for p in (profile.city, profile.country_region) if p]
            if loc_parts:
                lines.append(f"Location: {', '.join(loc_parts)}")
            if profile.about_me:
                lines.append(f"About / Career Summary: {profile.about_me.strip()[:400]}")
            else:
                missing_sections.append("About / Career Summary")
        except UserProfile.DoesNotExist:
            missing_sections.append("About / Career Summary")

        educations = list(Education.objects.filter(user=user).order_by("-is_current", "-start_date")[:6])
        if educations:
            edu_strs = []
            for e in educations:
                base = " ".join(p for p in (e.degree_type, f"in {e.major}" if e.major else "") if p).strip()
                entry = f"{base} at {e.school_name}".strip() if base else e.school_name
                details = []
                dr = _format_date_range(e.start_date, e.end_date, e.is_current)
                if dr:
                    details.append(dr)
                if e.gpa is not None:
                    details.append(f"GPA {e.gpa}")
                if details:
                    entry = f"{entry} ({', '.join(details)})"
                edu_strs.append(entry)
            lines.append(f"Education: {'; '.join(edu_strs)}")
        else:
            missing_sections.append("Education")

        experiences = list(WorkExperience.objects.filter(user=user).order_by("-is_current", "-start_date")[:6])
        if experiences:
            exp_strs = []
            for w in experiences:
                entry = f"{w.job_title} at {w.company}"
                details = []
                if w.job_type:
                    details.append(w.job_type)
                if w.location:
                    details.append(w.location)
                dr = _format_date_range(w.start_date, w.end_date, w.is_current)
                if dr:
                    details.append(dr)
                if details:
                    entry = f"{entry} ({', '.join(details)})"
                exp_strs.append(entry)
            lines.append(f"Work Experience: {'; '.join(exp_strs)}")
        else:
            missing_sections.append("Work Experience")

        try:
            ind_prof = user.industry_profile
            if ind_prof.industry_years_json:
                ind_strs = [f"{k}: {v} yrs" for k, v in list(ind_prof.industry_years_json.items())[:5]]
                lines.append(f"Industry Experience: {', '.join(ind_strs)}")
        except UserIndustryProfile.DoesNotExist:
            pass

        skills = list(
            UserSkill.objects.filter(user=user)
            .select_related("skill")
            .values_list("skill__name", flat=True)[:25]
        )
        if skills:
            lines.append(f"Profile Skills: {', '.join(skills)}")
        else:
            missing_sections.append("Skills")

        skill_scores = list(
            SkillScore.objects.filter(user=user)
            .select_related("skill")
            .order_by("-score")[:10]
        )
        if skill_scores:
            formatted = [f"{s.skill.name} ({s.score:.0f}%)" for s in skill_scores]
            lines.append(f"Assessed Skill Scores: {', '.join(formatted)}")

        matched_profs = list(
            ProfessionOfUser.objects.filter(user=user)
            .select_related("profession")
            .order_by("-match_score")[:5]
        )
        if matched_profs:
            formatted = [f"{p.profession.title} ({p.match_score:.0f}% match)" for p in matched_profs]
            lines.append(f"Matched Professions on Breneo: {', '.join(formatted)}")

        latest_test = SkillTestResult.objects.filter(user=user).order_by("-created_at").first()
        if latest_test:
            lines.append(
                f"Latest Skill Test Result: {latest_test.final_role} (Score: {latest_test.total_score})"
            )

        has_languages = False
        has_certifications = False
        try:
            resume = user.resume
            data = resume.data if isinstance(resume.data, dict) else {}
            if data:
                hl = _extract_bilingual_text(data.get("headline"))
                if hl:
                    lines.append(f"CV Headline: {hl}")
                summary = _extract_bilingual_text(data.get("summary"))
                if summary:
                    lines.append(f"CV Summary: {summary[:350]}")

                langs = [_extract_bilingual_text(item) for item in (data.get("languages") or [])]
                langs = [l for l in langs if l][:10]
                if langs:
                    has_languages = True
                    lines.append(f"Languages: {', '.join(langs)}")

                certs = [_extract_bilingual_text(item) for item in (data.get("certifications") or [])]
                certs = [c for c in certs if c][:10]
                if certs:
                    has_certifications = True
                    lines.append(f"Certifications: {'; '.join(certs)}")

                projects = [_extract_bilingual_text(item) for item in (data.get("projects") or [])]
                projects = [p for p in projects if p][:5]
                if projects:
                    lines.append(f"CV Projects: {'; '.join(projects)}")
        except UserResume.DoesNotExist:
            pass

        if not has_languages:
            missing_sections.append("Languages")
        if not has_certifications:
            missing_sections.append("Certifications")

        saved_jobs = list(
            SavedJob.objects.filter(user=user).select_related("job").order_by("-saved_at")[:5]
        )
        if saved_jobs:
            lines.append(f"Saved / Interested Jobs: {', '.join(sj.job.title for sj in saved_jobs)}")

        saved_courses = list(
            SavedCourse.objects.filter(user=user).select_related("course").order_by("-saved_at")[:5]
        )
        if saved_courses:
            lines.append(f"Saved Courses: {', '.join(sc.course.title for sc in saved_courses)}")

        completed_atoms = list(
            UserProgress.objects.filter(user=user, is_completed=True)
            .select_related("atom")
            .order_by("-last_attempted_at")[:8]
        )
        if completed_atoms:
            lines.append(
                f"Completed Learning Modules: {', '.join(up.atom.title for up in completed_atoms)}"
            )

        if missing_sections:
            lines.append(f"Missing/Empty Profile Sections: {', '.join(missing_sections)}")

        return "### Authenticated User's Breneo Profile\n" + "\n".join(lines)

    @staticmethod
    def _get_matching_jobs(tokens: list[str], user_skills: list[str]) -> tuple[str, list[dict]]:
        search_terms = list(dict.fromkeys(tokens + [s.lower() for s in user_skills[:5]]))
        if not search_terms:
            return "", []

        q = Q()
        for term in search_terms[:8]:
            q |= Q(title__icontains=term) | Q(description__icontains=term) | Q(required_skills__name__icontains=term)

        jobs = list(Job.objects.filter(q).prefetch_related("required_skills").distinct()[:5])
        if not jobs:
            return "", []

        lines = ["### Available Jobs on Breneo Platform"]
        sources = []
        for job in jobs:
            req_skills = ", ".join(job.required_skills.values_list("name", flat=True)[:8]) or "Not specified"
            salary_str = (
                f"{job.salary_min}-{job.salary_max}"
                if (job.salary_min or job.salary_max)
                else "Not specified"
            )
            lines.append(
                f"- {job.title} (ID: {job.id}) | Salary: {salary_str} | "
                f"Time to ready: {job.time_to_ready} | Required skills: {req_skills}"
            )
            sources.append({"type": "platform_job", "id": job.id, "title": job.title})
        return "\n".join(lines), sources

    @staticmethod
    def _get_matching_courses(tokens: list[str], user_skills: list[str]) -> tuple[str, list[dict]]:
        search_terms = list(dict.fromkeys(tokens + [s.lower() for s in user_skills[:5]]))
        if not search_terms:
            return "", []

        q = Q()
        for term in search_terms[:8]:
            q |= (
                Q(title__icontains=term)
                | Q(description__icontains=term)
                | Q(skills_taught__name__icontains=term)
            )

        courses = list(
            Course.objects.filter(q)
            .select_related("academy")
            .prefetch_related("skills_taught")
            .distinct()[:5]
        )
        if not courses:
            return "", []

        lines = ["### Available Courses on Breneo Platform"]
        sources = []
        for course in courses:
            taught = ", ".join(course.skills_taught.values_list("name", flat=True)[:8]) or "Not specified"
            provider = course.academy.name if course.academy else "Breneo"
            lines.append(
                f"- {course.title} (ID: {course.id}) by {provider} | "
                f"Level: {course.level or 'N/A'} | Language: {course.language or 'N/A'} | "
                f"Price: {course.price} | Skills taught: {taught}"
            )
            sources.append({"type": "platform_course", "id": course.id, "title": course.title})
        return "\n".join(lines), sources

    @staticmethod
    def _get_matching_professions(tokens: list[str]) -> tuple[str, list[dict]]:
        if not tokens:
            return "", []
        q = Q()
        for term in tokens[:6]:
            q |= Q(title__icontains=term) | Q(description__icontains=term) | Q(skills__name__icontains=term)
        profs = list(Profession.objects.filter(q).prefetch_related("skills").distinct()[:4])
        if not profs:
            return "", []

        lines = ["### Breneo Profession Catalog"]
        sources = []
        for prof in profs:
            skills = ", ".join(prof.skills.values_list("name", flat=True)[:8]) or "Not specified"
            desc = (prof.description or "")[:220]
            lines.append(f"- {prof.title}: {desc} | Key skills: {skills}")
            sources.append({"type": "platform_profession", "id": prof.id, "title": prof.title})
        return "\n".join(lines), sources
