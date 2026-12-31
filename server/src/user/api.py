from django.contrib.auth import authenticate
from django.db import connection

from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Profile
from .serializers import ProfileSerializer


class LoginAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @staticmethod
    def sanitize_string(s: str) -> str:
        return str(s or "").strip().lower()

    def post(self, request, *args, **kwargs):
        user = authenticate(
            username=self.sanitize_string(request.data.get("username")),
            password=str(request.data.get("password") or ""),
        )
        if not user:
            return Response(data=dict(error="Invalid username or password"), status=400)

        profile = Profile.objects.select_related("user").filter(user=user).first()
        if not profile:
            return Response(
                data=dict(error="This account has no role yet. Ask an administrator."),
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


class HealthAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return Response(data=dict(status="ok"), status=200)
