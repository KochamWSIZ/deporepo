from django.contrib import admin

from .models import Komentarz, Polubienie, Post

admin.site.register(Post)
admin.site.register(Komentarz)
admin.site.register(Polubienie)
