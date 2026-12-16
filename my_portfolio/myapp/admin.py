from django.contrib import admin
from django.utils import timezone

from .models import BlogPost


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'published', 'published_at', 'publisher')
    list_filter = ('published',)
    search_fields = ('title', 'excerpt', 'body')
    prepopulated_fields = {'slug': ('title',)}
    exclude = ('author', 'publisher', 'published_at')

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        return queryset.filter(author=request.user)

    def has_view_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            return obj.author_id == request.user.pk and super().has_view_permission(
                request, obj
            )
        return super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            return obj.author_id == request.user.pk and super().has_change_permission(
                request, obj
            )
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            return obj.author_id == request.user.pk and super().has_delete_permission(
                request, obj
            )
        return super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.author = request.user
        if obj.published and not obj.published_at:
            obj.published_at = timezone.now()
            obj.publisher = request.user
        elif not obj.published:
            obj.published_at = None
            obj.publisher = None
        super().save_model(request, obj, form, change)
