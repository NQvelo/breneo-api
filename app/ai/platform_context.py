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
    SkillScore,
    SkillTestResult,
    UserIndustryProfile,
    UserProfile,
    UserResume,
    UserSkill,
    WorkExperience,
)

_TOKEN_RE = re.compile(r"[\w\u10A0-\u10FF]{2,}", re.U)

_PERSONALIZATION_TRIGGERS = (
    "my ", "me ", "i ", "fit", "suit", "recommend", "profile", "resume", "cv",
    "ჩემ", "მე ", "მომიხდ", "შემეფერ", "რეკომენდ", "პროფილ", "უნარებ", "შედეგ",
    "job", "jobs", "course", "courses", "ვაკანსი", "სამსახურ", "კურს", "პროფესი",
)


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

        query_lower = (query or "").lower()
        sections: list[str] = []
        sources: list[dict] = []

        # Always include a compact, safe user profile summary when personalized guidance is relevant
        # or when the user asks about careers/skills/jobs/courses.
        include_profile = any(trigger in query_lower for trigger in _PERSONALIZATION_TRIGGERS)
        if include_profile:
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
        full_name = (user.get_full_name() or "").strip()
        if full_name:
            lines.append(f"Name: {full_name}")

        try:
            profile = user.profile
            loc_parts = [p for p in (profile.city, profile.country_region) if p]
            if loc_parts:
                lines.append(f"Location: {', '.join(loc_parts)}")
            if profile.about_me:
                lines.append(f"About: {profile.about_me[:300]}")
        except UserProfile.DoesNotExist:
            pass

        skills = list(
            UserSkill.objects.filter(user=user)
            .select_related("skill")
            .values_list("skill__name", flat=True)[:20]
        )
        if skills:
            lines.append(f"Profile Skills: {', '.join(skills)}")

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

        educations = list(Education.objects.filter(user=user).order_by("-start_date")[:4])
        if educations:
            edu_strs = [
                f"{e.degree_type} in {e.major} at {e.school_name}".strip()
                for e in educations
            ]
            lines.append(f"Education: {'; '.join(edu_strs)}")

        experiences = list(WorkExperience.objects.filter(user=user).order_by("-start_date")[:5])
        if experiences:
            exp_strs = [f"{w.job_title} at {w.company}" for w in experiences]
            lines.append(f"Work Experience: {'; '.join(exp_strs)}")

        try:
            ind_prof = user.industry_profile
            if ind_prof.industry_years_json:
                ind_strs = [f"{k}: {v} yrs" for k, v in list(ind_prof.industry_years_json.items())[:5]]
                lines.append(f"Industry Experience: {', '.join(ind_strs)}")
        except UserIndustryProfile.DoesNotExist:
            pass

        try:
            resume = user.resume
            if isinstance(resume.data, dict) and resume.data:
                headline = resume.data.get("headline")
                if isinstance(headline, dict):
                    hl = headline.get("en") or headline.get("ka")
                    if hl:
                        lines.append(f"CV Headline: {hl}")
        except UserResume.DoesNotExist:
            pass

        if not lines:
            return ""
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
