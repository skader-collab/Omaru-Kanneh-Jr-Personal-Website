from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import BlogPostForm
from .models import BlogPost


def visible_blog_posts(user):
    posts = BlogPost.objects.all()
    if user.is_superuser:
        return posts
    if user.is_authenticated and any(
        user.has_perm(permission)
        for permission in (
            'myapp.view_blogpost',
            'myapp.change_blogpost',
            'myapp.delete_blogpost',
        )
    ):
        return posts.filter(Q(published=True) | Q(author=user))
    return posts.filter(published=True)


def get_editable_post(user, slug):
    post = get_object_or_404(BlogPost, slug=slug)
    if not user.is_superuser and post.author_id != user.pk:
        raise Http404
    return post


def home(request):
    return render(request, 'index.html')


def about(request):
    return render(request, 'about.html')


def contact(request):
    return render(request, 'contact.html')


def blog(request):
    posts = visible_blog_posts(request.user)
    page_obj = Paginator(posts, 6).get_page(request.GET.get('page'))
    return render(request, 'blog.html', {
        'page_obj': page_obj,
        'form': BlogPostForm(),
    })


def blog_article(request, slug):
    post = get_object_or_404(BlogPost, slug=slug)
    can_view_draft = request.user.is_superuser or (
        request.user.is_authenticated
        and post.author_id == request.user.pk
        and request.user.has_perm('myapp.view_blogpost')
    )
    if not post.published and not can_view_draft:
        raise Http404
    return render(request, 'blog.html', {
        'article': post,
        'can_edit_article': (
            request.user.is_superuser
            or (
                post.author_id == request.user.pk
                and request.user.has_perm('myapp.change_blogpost')
            )
        ),
        'can_delete_article': (
            request.user.is_superuser
            or (
                post.author_id == request.user.pk
                and request.user.has_perm('myapp.delete_blogpost')
            )
        ),
    })


@login_required(login_url='blog_login')
@permission_required('myapp.add_blogpost', raise_exception=True)
def blog_create(request):
    if request.method != 'POST':
        return redirect('blog')
    form = BlogPostForm(request.POST, request.FILES)
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        if post.published:
            post.published_at = timezone.now()
            post.publisher = request.user
        post.save()
        messages.success(request, 'Article created.')
    else:
        messages.error(request, 'Please correct the errors in the article form.')
        return render(request, 'blog.html', {
            'page_obj': Paginator(
                visible_blog_posts(request.user), 6
            ).get_page(request.GET.get('page')),
            'form': form,
        }, status=400)
    return redirect('blog')


@login_required(login_url='blog_login')
@permission_required('myapp.change_blogpost', raise_exception=True)
def blog_edit(request, slug):
    post = get_editable_post(request.user, slug)
    if request.method == 'POST':
        was_published = post.published
        form = BlogPostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            post = form.save(commit=False)
            if post.published:
                if not was_published:
                    post.published_at = timezone.now()
                    post.publisher = request.user
            else:
                post.published_at = None
                post.publisher = None
            post.save()
            messages.success(request, 'Article updated.')
            return redirect('blog_article', slug=post.slug)
    else:
        form = BlogPostForm(instance=post)
    return render(request, 'blog.html', {'form': form, 'editing': post})


@login_required(login_url='blog_login')
@permission_required('myapp.delete_blogpost', raise_exception=True)
def blog_delete(request, slug):
    post = get_editable_post(request.user, slug)
    if request.method == 'POST':
        post.delete()
        messages.success(request, 'Article deleted.')
    return redirect('blog')