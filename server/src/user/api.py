from django.contrib.auth import authenticate

from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from koya_proposals.parsers import get_text

from .models import Profile
from .serializers import ProfileSerializer
from .throttles import LoginRateThrottle


class LoginAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        user = authenticate(
            username=get_text(request, "username").strip().lower(),
            password=get_text(request, "password"),
        )
        if not user:
            return Response(data=dict(error="Invalid username or password"), status=400)

        profile = Profile.objects.select_related("user").filter(user=user).first()
        if not profile:
            return Response(
                data=dict(error="This account has no role yet. Ask an administrator."),
                status=400,
            )

        role = get_text(request, "role")
        if role and role != profile.role:
            label = profile.get_role_display()
            return Response(
                data=dict(
                    error=f"This is a {label} account. Choose {label} to sign in."
                ),
                status=400,
            )

        token, _ = Token.objects.get_or_create(user=user)

        return Response(
            data=dict(profile=ProfileSerializer(profile).data, token=token.key),
            status=200,
        )


class RetrieveProfileAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            data=ProfileSerializer(request.user.profile).data,
            status=200,
        )
