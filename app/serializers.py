from rest_framework import serializers
from .models import (
    Assessment,
    Badge,
    DynamicTechQuestion,
    CareerCategory,
    CareerQuestion,
    CareerOption,
    DynamicSoftSkillsQuestion,
    Profession,
    ProfessionOfUser,
    SkillTestResult,
    TemporaryAcademy,
    TemporaryEmployer,
    Industry,
    SocialLinks,
    Academy,
    Employer,
    UserProfile,
    TemporaryUser,
    Course,
    SavedCourse,
    SavedJob,
    Education,
    WorkExperience,
    Skill,
    UserSkill,
    SubscriptionPlan,
    Notification,
    JobNotification,
)
import uuid
import json
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.exceptions import AuthenticationFailed
from django.contrib.auth import authenticate,get_user_model
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth.models import User
from .models import Academy,UserProfile,TemporaryUser
from django.contrib.auth.hashers import make_password, check_password
User = get_user_model()



# --------------------------
# Assessment & Badge
# --------------------------
class AssessmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assessment
        fields = ['id', 'name', 'status', 'completed_at']


class BadgeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Badge
        fields = ['id', 'name', 'achieved_at']


# --------------------------
# Technical Questions
# --------------------------
class QuestionTechSerializer(serializers.ModelSerializer):
    class Meta:
        model = DynamicTechQuestion
        fields = [
            "id",
            "questionid",
            "questiontext",
            "RoleMapping",
            "skill",
            "difficulty",
            "option1",
            "option2",
            "option3",
            "option4",
            "option5",
            "correct_option",
            "isactive",
            "createdat",
            "updatedat",
        ]


# --------------------------
# Career Questions
# --------------------------
class CareerOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CareerOption
        fields = ['id', 'text', 'RoleMapping']


class CareerQuestionSerializer(serializers.ModelSerializer):
    options = CareerOptionSerializer(many=True, read_only=True)

    class Meta:
        model = CareerQuestion
        fields = ['id', 'text', 'options']


class CareerCategorySerializer(serializers.ModelSerializer):
    questions = CareerQuestionSerializer(many=True, read_only=True)

    class Meta:
        model = CareerCategory
        fields = ['id', 'code', 'title', 'questions']


# --------------------------
# Soft Skills Questions
# --------------------------
class QuestionSoftSkillsSerializer(serializers.ModelSerializer):
    class Meta:
        model = DynamicSoftSkillsQuestion
        fields = [
            "id",
            "questionid",
            "questiontext",
            "RoleMapping",
            "skill",
            "difficulty",
            "option1",
            "option2",
            "option3",
            "option4",
            "option5",
            "correct_option",
            "isactive",
            "createdat",
            "updatedat",
        ]


class ProfessionSerializer(serializers.ModelSerializer):
    """Full profession info: title, description, skills, market_popularity, relevant_courses."""
    skills = serializers.SlugRelatedField(many=True, read_only=True, slug_field="name")
    relevant_courses = serializers.SlugRelatedField(many=True, read_only=True, slug_field="title")

    class Meta:
        model = Profession
        fields = [
            "id",
            "title",
            "description",
            "skills",
            "market_popularity",
            "relevant_courses",
            "created_at",
            "updated_at",
        ]


class ProfessionOfUserSerializer(serializers.ModelSerializer):
    profession = ProfessionSerializer(read_only=True)

    class Meta:
        model = ProfessionOfUser
        fields = ["id", "profession", "match_score", "created_at"]


class SkillTestResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = SkillTestResult
        fields = ['id', 'user', 'final_role', 'total_score', 'skills_json', 'created_at', 'updated_at']
        read_only_fields = ['user', 'created_at', 'updated_at']



# ---------- User Detail ---------------------

class UserCourseMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ["id", "title"]


class UserDetailSerializer(serializers.ModelSerializer):
    courses = UserCourseMiniSerializer(many=True, read_only=True, source="user_courses")
    social_links = serializers.SerializerMethodField()
    profile_image_url = serializers.SerializerMethodField()
    about_me = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "about_me",
            "profile_image_url",
            "courses",
            "social_links",
        ]

    def get_profile_image_url(self, obj):
        """აბრუნებს იუზერის პროფილის ფოტოს URL-ს."""
        profile = getattr(obj, "profile", None)
        if profile and profile.profile_image:
            try:
                request = self.context.get("request")
                return (
                    request.build_absolute_uri(profile.profile_image.url)
                    if request
                    else profile.profile_image.url
                )
            except:
                return None
        return None

    def get_social_links(self, obj):
        if hasattr(obj, "social_links"):
            return {
                "github": obj.social_links.github,
                "linkedin": obj.social_links.linkedin,
                "facebook": obj.social_links.facebook,
                "instagram": obj.social_links.instagram,
                "dribbble": obj.social_links.dribbble,
                "behance": obj.social_links.behance,
            }
        return {}

    def get_about_me(self, obj):
        profile = getattr(obj, "profile", None)
        return getattr(profile, "about_me", None)


#--------- Academy Detail ---------------------



class CourseMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ["id", "title"]

class AcademyDetailSerializer(serializers.ModelSerializer):
    courses = CourseMiniSerializer(many=True, read_only=True)
    social_links = serializers.SerializerMethodField()
    profile_image_url = serializers.SerializerMethodField()

    class Meta:
        model = Academy
        fields = [
            "id",
            "name",
            "email",
            "phone_number",
            "description",
            "website",
            "profile_image_url",
            "courses",
            "social_links",
        ]

    def get_profile_image_url(self, obj):
        if obj.profile_image:
            try:
                request = self.context.get("request")
                return request.build_absolute_uri(obj.profile_image.url) if request else obj.profile_image.url
            except:
                return None
        return None

    def get_social_links(self, obj):
        if hasattr(obj, "social_links"):
            return {
                "github": obj.social_links.github,
                "linkedin": obj.social_links.linkedin,
                "facebook": obj.social_links.facebook,
                "instagram": obj.social_links.instagram,
            }
        return {}
    
# --------------------------
# Courses (List / Filters)
# --------------------------
class CourseSkillOutSerializer(serializers.ModelSerializer):
    """Skills taught on a course (read-only in course payloads)."""

    class Meta:
        model = Skill
        fields = ["id", "name"]


class CourseEnrolledUserSerializer(serializers.ModelSerializer):
    """Users enrolled on a course (M2M enrolled_users)."""

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name"]


class CourseListSerializer(serializers.ModelSerializer):
    cover_image_url = serializers.SerializerMethodField()
    lecturer_photo_url = serializers.SerializerMethodField()
    required_skills = serializers.SlugRelatedField(
        many=True, read_only=True, slug_field="name"
    )
    skills_taught = CourseSkillOutSerializer(many=True, read_only=True)
    enrolled_users = CourseEnrolledUserSerializer(many=True, read_only=True)
    academy_id = serializers.SerializerMethodField()
    academy_name = serializers.SerializerMethodField()
    is_enrolled = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = [
            "id",
            "title",
            "academy_id",
            "academy_name",
            "cover_image_url",
            "description",
            "level",
            "language",
            "location",
            "price",
            "lessons_count",
            "total_duration",
            "required_skills",
            "skills_taught",
            "enrolled_users",
            "registration_link",
            "lecturer_name",
            "lecturer_photo_url",
            "is_enrolled",
        ]

    def get_cover_image_url(self, obj):
        if not obj.cover_image:
            return None
        try:
            request = self.context.get("request")
            return (
                request.build_absolute_uri(obj.cover_image.url)
                if request
                else obj.cover_image.url
            )
        except Exception:
            return None

    def get_lecturer_photo_url(self, obj):
        if not obj.lecturer_photo:
            return None
        try:
            request = self.context.get("request")
            return (
                request.build_absolute_uri(obj.lecturer_photo.url)
                if request
                else obj.lecturer_photo.url
            )
        except Exception:
            return None

    def get_academy_id(self, obj):
        return obj.academy_id

    def get_academy_name(self, obj):
        return obj.academy.name if obj.academy_id else None

    def get_is_enrolled(self, obj):
        enrolled_course_ids = self.context.get("enrolled_course_ids") or set()
        return obj.id in enrolled_course_ids


class SkillInputField(serializers.Field):
    """
    Accept skills as:
    - pk (int / numeric string)
    - name (string)
    - object {"id": ..., "name": ...} (same shape as course list responses)
    """

    default_error_messages = {
        "not_found": 'Skill "{value}" was not found.',
        "invalid": "Invalid skill value. Expected id, name, or {{id, name}}.",
    }

    def to_internal_value(self, data):
        if isinstance(data, Skill):
            return data

        if isinstance(data, dict):
            skill_id = data.get("id")
            name = data.get("name")
            if skill_id is not None and skill_id != "":
                skill = Skill.objects.filter(pk=skill_id).first()
                if skill:
                    return skill
            if name:
                skill = Skill.objects.filter(name__iexact=str(name).strip()).first()
                if skill:
                    return skill
                self.fail("not_found", value=name)
            self.fail("invalid")

        if isinstance(data, int) or (isinstance(data, str) and data.strip().isdigit()):
            skill = Skill.objects.filter(pk=int(data)).first()
            if skill:
                return skill
            self.fail("not_found", value=data)

        if isinstance(data, str) and data.strip():
            skill = Skill.objects.filter(name__iexact=data.strip()).first()
            if skill:
                return skill
            self.fail("not_found", value=data)

        self.fail("invalid")

    def to_representation(self, value):
        return value.pk if isinstance(value, Skill) else value


class CourseManageSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False, allow_blank=True)
    required_skills = serializers.ListField(
        child=SkillInputField(), required=False, allow_empty=True
    )
    skills_taught = serializers.ListField(
        child=SkillInputField(), required=False, allow_empty=True
    )
    enrolled_users = serializers.PrimaryKeyRelatedField(
        many=True, queryset=User.objects.all(), required=False
    )
    price = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True
    )
    lessons_count = serializers.IntegerField(required=False, allow_null=True)
    registration_link = serializers.URLField(
        required=False, allow_blank=True, allow_null=True
    )

    class Meta:
        model = Course
        fields = [
            "id",
            "title",
            "cover_image",
            "description",
            "level",
            "language",
            "location",
            "price",
            "lessons_count",
            "total_duration",
            "required_skills",
            "skills_taught",
            "enrolled_users",
            "registration_link",
            "lecturer_name",
            "lecturer_photo",
        ]
        extra_kwargs = {
            "title": {"required": False},
            "cover_image": {"required": False, "allow_null": True},
            "lecturer_photo": {"required": False, "allow_null": True},
        }

    @staticmethod
    def _normalize_list(value):
        if value is None or value == "":
            return []
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            if text.startswith("["):
                try:
                    parsed = json.loads(text)
                    return parsed if isinstance(parsed, list) else [parsed]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in text.split(",") if part.strip()]
        if isinstance(value, (list, tuple)):
            return list(value)
        return [value]

    def to_internal_value(self, data):
        # QueryDict / multipart-safe mutable copy
        if hasattr(data, "lists"):
            mutable = {}
            for key in data.keys():
                values = data.getlist(key) if hasattr(data, "getlist") else [data.get(key)]
                mutable[key] = values if len(values) > 1 else values[0]
            data = mutable
        else:
            data = dict(data)

        for field in ("required_skills", "skills_taught", "enrolled_users"):
            if field in data:
                data[field] = self._normalize_list(data.get(field))

        if data.get("price") == "":
            data["price"] = 0
        if data.get("lessons_count") == "":
            data["lessons_count"] = 0
        if data.get("registration_link") == "":
            data["registration_link"] = None

        return super().to_internal_value(data)

    def validate_price(self, value):
        if value in ("", None):
            return 0
        return value

    def validate_lessons_count(self, value):
        if value in ("", None):
            return 0
        return value

    def validate_registration_link(self, value):
        if value == "":
            return None
        return value

    def validate(self, attrs):
        # Create requires a title; updates may omit it.
        if not self.instance and not attrs.get("title"):
            raise serializers.ValidationError({"title": "This field is required."})
        return attrs

    def create(self, validated_data):
        required_skills = validated_data.pop("required_skills", None)
        skills_taught = validated_data.pop("skills_taught", None)
        enrolled_users = validated_data.pop("enrolled_users", None)

        if not validated_data.get("id"):
            validated_data["id"] = str(uuid.uuid4())

        if validated_data.get("price") is None:
            validated_data["price"] = 0
        if validated_data.get("lessons_count") is None:
            validated_data["lessons_count"] = 0

        course = Course.objects.create(**validated_data)

        if required_skills is not None:
            course.required_skills.set(required_skills)
        if skills_taught is not None:
            course.skills_taught.set(skills_taught)
        if enrolled_users is not None:
            course.enrolled_users.set(enrolled_users)
        return course

    def update(self, instance, validated_data):
        # Course id is the URL PK — never overwrite from body.
        validated_data.pop("id", None)
        required_skills = validated_data.pop("required_skills", None)
        skills_taught = validated_data.pop("skills_taught", None)
        enrolled_users = validated_data.pop("enrolled_users", None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if required_skills is not None:
            instance.required_skills.set(required_skills)
        if skills_taught is not None:
            instance.skills_taught.set(skills_taught)
        if enrolled_users is not None:
            instance.enrolled_users.set(enrolled_users)
        return instance

# ------- User Registration ---------------------


class RegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TemporaryUser
        fields = ["first_name", "last_name", "email", "password", "phone_number"]
        extra_kwargs = {"password": {"write_only": True}}
        validators = []

    def create(self, validated_data):
        validated_data["password"] = make_password(validated_data["password"])
        temp_user = TemporaryUser.objects.create(**validated_data)
        temp_user.generate_verification_code()
        return temp_user

# --------------------------
# Academy Registration
# --------------------------
class TemporaryAcademyRegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TemporaryAcademy
        fields = ["name", "email", "password", "phone_number", "description", "website"]
        extra_kwargs = {"password": {"write_only": True}}
        validators = []

    def create(self, validated_data):
        validated_data["password"] = make_password(validated_data["password"])
        temp_academy = TemporaryAcademy.objects.create(**validated_data)
        temp_academy.generate_verification_code()
        return temp_academy







# --------------------------
# Token Serializer
# --------------------------

User = get_user_model()

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        identifier = attrs.get("username")
        password = attrs.get("password")

        user = None
        user = User.objects.filter(email__iexact=identifier).first()

        if not user and " " in identifier:
            first_name, last_name = identifier.split(" ", 1)
            user = User.objects.filter(
                first_name__iexact=first_name.strip(),
                last_name__iexact=last_name.strip()
            ).first()

        # ======================= USER / EMPLOYER LOGIN (password on User) ==========================
        if user and user.check_password(password):
            attrs["username"] = user.email
            data = super().validate(attrs)

            refresh = self.get_token(user)
            access = refresh.access_token

            employer = getattr(user, "employer", None)
            if employer is not None:
                data.update({
                    "access": str(access),
                    "refresh": str(refresh),
                    "user_type": "employer",
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": employer.email,
                    "role_in_company": employer.role_in_company,
                })
                return data

            profile = getattr(user, "profile", None)
            phone_number = getattr(profile, "phone_number", None)
            profile_image_url = profile.profile_image.url if profile and profile.profile_image else None

            data.update({
                "access": str(access),
                "refresh": str(refresh),
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "phone_number": phone_number,
                "profile_image": profile_image_url,
                "user_type": "user"
            })
            return data

        # ====================== ACADEMY LOGIN =========================
        academy = (
            Academy.objects.filter(user__email__iexact=identifier).first()
            or Academy.objects.filter(user__first_name__iexact=identifier).first()
        )

        if academy and check_password(password, academy.password):
            refresh = RefreshToken.for_user(academy.user)
            access = refresh.access_token

            profile_image_url = getattr(academy, "profile_image", None)
            if profile_image_url and hasattr(profile_image_url, "url"):
                profile_image_url = profile_image_url.url

            return {
                "access": str(access),
                "refresh": str(refresh),
                "user_type": "academy",
                "name": academy.name,
                "email": academy.email,
                "phone_number": academy.phone_number,
                "profile_image": profile_image_url,
            }

        # ====================== INVALID LOGIN =========================
        raise AuthenticationFailed("Invalid email/full name or password.")



class VerifyCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)





class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

class PasswordResetVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)

class SetNewPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError("Passwords do not match")
        return data









class UserProfileUpdateSerializer(serializers.ModelSerializer):
    phone_number = serializers.CharField(source="profile.phone_number", allow_blank=True, required=False)
    profile_image = serializers.ImageField(source="profile.profile_image", allow_null=True, required=False)
    id = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = ["id","first_name", "last_name", "email", "phone_number", "profile_image"]
        extra_kwargs = {
            "first_name": {"required": False},
            "last_name": {"required": False},
            "email": {"required": False},
        }

    def validate_email(self, value):
        user = self.context["request"].user
        if User.objects.exclude(pk=user.pk).filter(email__iexact=value).exists():
            raise serializers.ValidationError("this mail already taken")
        return value

    def update(self, instance, validated_data):
        profile_data = validated_data.pop("profile", {})

        # update user fields
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.save()

        # Only create/update UserProfile for regular users, not academies or employers
        if not Academy.objects.filter(user=instance).exists() and not Employer.objects.filter(
            user=instance
        ).exists():
            profile, _ = UserProfile.objects.get_or_create(user=instance)
            if "phone_number" in profile_data:
                profile.phone_number = profile_data.get("phone_number")
            if "profile_image" in profile_data:
                profile.profile_image = profile_data.get("profile_image")
            profile.save()
        return instance


class AcademyUpdateSerializer(serializers.ModelSerializer):
    """
    Academy display name lives on the linked User: Academy.name -> user.first_name.
    PATCH may send either `name` or `first_name`; both update User.first_name.
    """
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(required=False, allow_blank=True, source="user.first_name")
    email = serializers.EmailField(required=False, source="user.email")

    class Meta:
        model = Academy
        fields = ["id", "name", "email", "phone_number", "description", "website", "profile_image"]
        extra_kwargs = {
            "phone_number": {"required": False},
            "description": {"required": False},
            "website": {"required": False},
            "profile_image": {"required": False, "allow_null": True},
        }

    def to_internal_value(self, data):
        # Accept `first_name` as alias for `name` (User table field).
        if hasattr(data, "copy"):
            data = data.copy()
        if data.get("first_name") is not None and data.get("name") is None:
            data["name"] = data.get("first_name")
        return super().to_internal_value(data)

    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if user_data:
            for attr, value in user_data.items():
                setattr(instance.user, attr, value)
            instance.user.save()
        return instance

    def validate_email(self, value):
        instance = getattr(self, "instance", None)
        if instance and instance.user_id:
            if User.objects.exclude(pk=instance.user_id).filter(email__iexact=value).exists():
                raise serializers.ValidationError("this mail already taken")
        elif User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("this mail already taken")
        return value


class IndustrySerializer(serializers.ModelSerializer):
    class Meta:
        model = Industry
        fields = ["id", "name"]


class TemporaryEmployerRegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TemporaryEmployer
        fields = [
            "first_name",
            "last_name",
            "email",
            "password",
            "role_in_company",
        ]
        extra_kwargs = {
            "password": {"write_only": True},
            # The registration view updates pending signups when resending a code.
            "email": {"validators": []},
            "role_in_company": {"required": False, "allow_blank": True},
        }
        validators = []

    def validate(self, attrs):
        fn = (attrs.get("first_name") or "").strip()
        ln = (attrs.get("last_name") or "").strip()
        if not fn or not ln:
            raise serializers.ValidationError(
                "first_name and last_name are required."
            )
        attrs["first_name"] = fn
        attrs["last_name"] = ln
        return attrs

    def create(self, validated_data):
        validated_data["password"] = make_password(validated_data["password"])
        return TemporaryEmployer.objects.create(**validated_data)


class EmployerUpdateSerializer(serializers.ModelSerializer):
    """Personal name on User; role_in_company on Employer."""
    id = serializers.IntegerField(read_only=True)
    first_name = serializers.CharField(required=False, allow_blank=True, source="user.first_name")
    last_name = serializers.CharField(required=False, allow_blank=True, source="user.last_name")
    email = serializers.EmailField(required=False, source="user.email")

    class Meta:
        model = Employer
        fields = ["id", "first_name", "last_name", "email", "role_in_company"]
        extra_kwargs = {"role_in_company": {"required": False, "allow_blank": True}}

    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if user_data:
            for attr, value in user_data.items():
                setattr(instance.user, attr, value)
            instance.user.save()
        return instance

    def validate_email(self, value):
        instance = getattr(self, "instance", None)
        if instance and instance.user_id:
            if User.objects.exclude(pk=instance.user_id).filter(email__iexact=value).exists():
                raise serializers.ValidationError("this mail already taken")
        elif User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("this mail already taken")
        return value


class EmployerChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, data):
        if data["new_password"] != data["confirm_password"]:
            raise serializers.ValidationError("Passwords do not match")
        return data

    def validate_old_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Old password is incorrect")
        return value


#------------ User Change Password -------------------


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError("Passwords do not match")
        return data
    


#------------ Academy Change Password -----------------



class AcademyChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError("Passwords do not match")
        return data

    def validate_old_password(self, value):
        academy = self.context['request'].user
        if not check_password(value, academy.password):
            raise serializers.ValidationError("Old password is incorrect")
        return value
    




#------------------- person information -----------------

class UserProfileSerializer(serializers.ModelSerializer):
    profile_image_url = serializers.SerializerMethodField(read_only=True)
    about_me = serializers.CharField(allow_blank=True, allow_null=True, required=False)

    class Meta:
        model = UserProfile
        fields = [
            "id",
            "phone_number",
            "country_region",
            "city",
            "profile_image",
            "profile_image_url",
            "about_me",
        ]

    def get_profile_image_url(self, obj):
        if obj.profile_image:
            try:
                return obj.profile_image.url
            except Exception:
                return None
        return None

    def get_about_me(self, obj):
        return obj.about_me or ""

    def update(self, instance, validated_data):
        instance.phone_number = validated_data.get("phone_number", instance.phone_number)
        instance.country_region = validated_data.get("country_region", instance.country_region)
        instance.city = validated_data.get("city", instance.city)
        instance.about_me = validated_data.get("about_me", instance.about_me)
        if "profile_image" in validated_data:
            instance.profile_image = validated_data["profile_image"] or None
        instance.save()
        return instance


class SocialLinksSerializer(serializers.ModelSerializer):
    class Meta:
        model = SocialLinks
        fields = "__all__"
        read_only_fields = ["user", "academy", "employer"]


class PublicSocialLinksSerializer(serializers.ModelSerializer):
    class Meta:
        model = SocialLinks
        fields = [
            "github",
            "linkedin",
            "facebook",
            "instagram",
            "dribbble",
            "behance",
        ]


# --------------------------
# Personal profile (User + UserProfile + social_links)
# --------------------------
class PersonalProfileSerializer(serializers.Serializer):
    """For GET/PUT /api/me/profile: User + UserProfile fields."""
    email = serializers.EmailField(required=False)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    phone_number = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    country_region = serializers.CharField(required=False, allow_blank=True)
    city = serializers.CharField(required=False, allow_blank=True)
    about_me = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    profile_image = serializers.ImageField(required=False, allow_null=True)
    social_links = SocialLinksSerializer(required=False, read_only=True)


# --------------------------
# Education & WorkExperience
# --------------------------
class EducationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Education
        fields = [
            "id",
            "school_name",
            "major",
            "degree_type",
            "gpa",
            "start_date",
            "end_date",
            "is_current",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, data):
        if data.get("is_current") and data.get("end_date") is not None:
            raise serializers.ValidationError(
                {"end_date": "end_date must be null when is_current is True."}
            )
        start = data.get("start_date")
        end = data.get("end_date")
        if start and end and start > end:
            raise serializers.ValidationError(
                {"end_date": "end_date must be on or after start_date."}
            )
        return data


class WorkExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkExperience
        fields = [
            "id",
            "job_title",
            "company",
            "job_type",
            "location",
            "start_date",
            "end_date",
            "is_current",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, data):
        if data.get("is_current") and data.get("end_date") is not None:
            raise serializers.ValidationError(
                {"end_date": "end_date must be null when is_current is True."}
            )
        start = data.get("start_date")
        end = data.get("end_date")
        if start and end and start > end:
            raise serializers.ValidationError(
                {"end_date": "end_date must be on or after start_date."}
            )
        return data


# --------------------------
# Skills: search + attach/detach
# --------------------------
class SkillSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ["id", "name"]


class UserSkillAttachSerializer(serializers.Serializer):
    """Body: { \"name\": \"React\" } - attach existing skill or create + attach."""
    name = serializers.CharField(max_length=100)


class UserSkillResponseSerializer(serializers.ModelSerializer):
    """Attached skill with id and name for POST /api/me/skills response."""
    skill_id = serializers.IntegerField(source="skill.id")
    skill_name = serializers.CharField(source="skill.name")

    class Meta:
        model = UserSkill
        fields = ["id", "skill_id", "skill_name", "created_at"]


#---------------- Saved Courses and Jobs ----------------


class SavedJobSerializer(serializers.ModelSerializer):
    job = serializers.IntegerField(write_only=True)
    job_title = serializers.CharField(source="job.title", read_only=True)

    class Meta:
        model = SavedJob
        fields = ["id", "job", "job_title", "saved_at"]

    def create(self, validated_data):
        job_id = validated_data.pop("job")
        return SavedJob.objects.create(
            user=self.context["request"].user,
            job_id=job_id,
            **validated_data
        )



class SavedCourseSerializer(serializers.ModelSerializer):
    course = serializers.IntegerField(write_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)

    class Meta:
        model = SavedCourse
        fields = ["id", "course", "course_title", "saved_at"]

    def create(self, validated_data):
        course_id = validated_data.pop("course")
        return SavedCourse.objects.create(
            user=self.context["request"].user,
            course_id=course_id,
            **validated_data
        )


#---------------- Subscription Plans ----------------

class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = ["id", "name", "price", "duration_days", "description", "audience"]


# ---------------- Notifications ----------------


def _notification_kind_from_metadata(metadata, explicit_kind=""):
    if explicit_kind:
        return explicit_kind
    if isinstance(metadata, dict):
        return metadata.get("kind") or ""
    return ""


class NotificationSerializer(serializers.ModelSerializer):
    recipient_id = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            "id",
            "title",
            "message",
            "type",
            "recipient_id",
            "is_read",
            "kind",
            "metadata",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_recipient_id(self, obj):
        if obj.recipient_id is None:
            return None
        return str(obj.recipient_id)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["id"] = str(instance.pk)
        return data


class NotificationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["title", "message", "type", "kind", "metadata"]

    def validate_type(self, value):
        allowed = {c[0] for c in Notification.TYPE_CHOICES}
        if value not in allowed:
            raise serializers.ValidationError(
                f"type must be one of: {', '.join(sorted(allowed))}"
            )
        return value

    def create(self, validated_data):
        request = self.context["request"]
        metadata = validated_data.pop("metadata", None) or {}
        if not isinstance(metadata, dict):
            metadata = {}
        kind = _notification_kind_from_metadata(
            metadata, validated_data.pop("kind", "") or ""
        )
        return Notification.objects.create(
            recipient=request.user,
            kind=kind,
            metadata=metadata,
            **validated_data,
        )


class InternalNotificationCreateSerializer(serializers.Serializer):
    recipient_id = serializers.CharField()
    title = serializers.CharField(max_length=255)
    message = serializers.CharField()
    type = serializers.ChoiceField(choices=Notification.TYPE_CHOICES, default="info")
    kind = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    metadata = serializers.JSONField(required=False, default=dict)

    def validate_recipient_id(self, value):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        try:
            pk = int(value)
        except (TypeError, ValueError):
            raise serializers.ValidationError("recipient_id must be a valid user id.")
        if not User.objects.filter(pk=pk).exists():
            raise serializers.ValidationError("User not found.")
        return pk

    def validate_metadata(self, value):
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise serializers.ValidationError("metadata must be a JSON object.")
        return value

    def create(self, validated_data):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        recipient = User.objects.get(pk=validated_data["recipient_id"])
        metadata = validated_data.get("metadata") or {}
        kind = _notification_kind_from_metadata(
            metadata, validated_data.get("kind") or ""
        )
        return Notification.objects.create(
            recipient=recipient,
            title=validated_data["title"],
            message=validated_data["message"],
            type=validated_data["type"],
            kind=kind,
            metadata=metadata,
            is_read=False,
        )


class JobNotificationCreateSerializer(serializers.Serializer):
    job_id = serializers.CharField(max_length=128)

