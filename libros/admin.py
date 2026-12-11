from django.contrib import admin

from .models import Genre, Libro


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Libro)
class LibroAdmin(admin.ModelAdmin):
    list_display = ("titulo", "autor", "owner", "genre", "status", "isbn")
    list_filter = ("status", "genre")
    search_fields = ("titulo", "autor", "isbn", "owner__username")
    readonly_fields = ("created_at", "updated_at")
