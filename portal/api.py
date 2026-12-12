"""
Opcjonalne API REST (Django REST Framework) z dokładnie tymi samymi regułami
widoczności i ochrony przed IDOR co widoki HTML.
"""

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from grupy.models import Grupa
from konta.models import BlokadaUzytkownika, Uzytkownik
from konta.uprawnienia import KOMUNIKAT_ODMOWY, zapisz_zdarzenie_audytu
from konta.models import LogAudytu
from tresci.models import Post
from wiadomosci.models import Rozmowa


class PostSerializer(serializers.ModelSerializer):
    autor_login = serializers.CharField(source="autor.username", read_only=True)
    grupa_nazwa = serializers.CharField(source="grupa.nazwa", read_only=True, default=None)

    class Meta:
        model = Post
        fields = ("id", "autor_login", "grupa_nazwa", "tresc", "widocznosc", "utworzono")
        read_only_fields = ("id", "autor_login", "grupa_nazwa", "utworzono")


class GrupaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Grupa
        fields = ("id", "nazwa", "opis", "typ", "utworzono")


class UzytkownikPublicznySerializer(serializers.ModelSerializer):
    """Minimalizacja danych: nigdy nie zwraca adresu e-mail ani ukrytych pól prywatnych."""

    miasto = serializers.SerializerMethodField()
    opis = serializers.SerializerMethodField()

    class Meta:
        model = Uzytkownik
        fields = ("id", "username", "profil_publiczny", "miasto", "opis")

    def get_miasto(self, obj):
        request = self.context.get("request")
        if obj.profil_publiczny or (request and (obj.pk == request.user.pk or request.user.czy_znajomy(obj))):
            return obj.miasto
        return ""

    def get_opis(self, obj):
        request = self.context.get("request")
        if obj.profil_publiczny or (request and (obj.pk == request.user.pk or request.user.czy_znajomy(obj))):
            return obj.opis
        return ""


class RozmowaSerializer(serializers.ModelSerializer):
    uczestnik1_login = serializers.CharField(source="uczestnik1.username", read_only=True)
    uczestnik2_login = serializers.CharField(source="uczestnik2.username", read_only=True)

    class Meta:
        model = Rozmowa
        fields = ("id", "uczestnik1_login", "uczestnik2_login", "zaktualizowano")


def _api_403(request, obiekt_typ, obiekt_id=None):
    zapisz_zdarzenie_audytu(
        request,
        akcja=LogAudytu.Akcja.ODMOWA_DOSTEPU,
        obiekt_typ=f"API:{obiekt_typ}",
        obiekt_id=obiekt_id,
        szczegoly="Odmowa dostępu w API REST",
    )
    return Response({"detail": KOMUNIKAT_ODMOWY}, status=status.HTTP_403_FORBIDDEN)


class ApiPostyListaView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        posty = Post.objects.widoczne_dla(request.user).select_related("autor", "grupa")[:50]
        return Response(PostSerializer(posty, many=True).data)

    def post(self, request):
        if request.user.czy_zablokowany():
            return _api_403(request, "Post")
        serializer = PostSerializer(data=request.data)
        if serializer.is_valid():
            post = serializer.save(autor=request.user)
            return Response(PostSerializer(post).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ApiPostSzczegolyView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            post = Post.objects.widoczne_dla(request.user).select_related("autor", "grupa").get(pk=pk)
        except Post.DoesNotExist:
            return _api_403(request, "Post", pk)
        return Response(PostSerializer(post).data)


class ApiGrupyListaView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        grupy = Grupa.objects.widoczne_dla(request.user)[:50]
        return Response(GrupaSerializer(grupy, many=True).data)


class ApiUzytkownicyListaView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        wykluczeni = BlokadaUzytkownika.pobierz_id_wykluczonych(request.user)
        uzytkownicy = Uzytkownik.objects.filter(is_active=True).exclude(id__in=wykluczeni)[:50]
        return Response(
            UzytkownikPublicznySerializer(uzytkownicy, many=True, context={"request": request}).data
        )


class ApiRozmowyListaView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rozmowy = Rozmowa.objects.widoczne_dla(request.user).select_related("uczestnik1", "uczestnik2")
        return Response(RozmowaSerializer(rozmowy, many=True).data)


class ApiRozmowaSzczegolyView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            rozmowa = Rozmowa.objects.widoczne_dla(request.user).get(pk=pk)
        except Rozmowa.DoesNotExist:
            return _api_403(request, "Rozmowa", pk)
        return Response(RozmowaSerializer(rozmowa).data)
