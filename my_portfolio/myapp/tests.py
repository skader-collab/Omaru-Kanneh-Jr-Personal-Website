from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import BlogPost


@override_settings(
    SECURE_SSL_REDIRECT=False,
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class BlogViewsTests(TestCase):
    def setUp(self):
        self.author = self.create_author('author')
        self.other_author = self.create_author('other-author')
        self.post = BlogPost.objects.create(
            title='A published story',
            excerpt='A short summary',
            body='The full article body.',
            published=True,
            author=self.author,
        )
        self.draft = BlogPost.objects.create(
            title='A private draft',
            excerpt='Not for public view',
            body='Draft content.',
            author=self.author,
        )
        self.other_post = BlogPost.objects.create(
            title="Another author's article",
            excerpt='Written by someone else',
            body='Private editorial notes.',
            author=self.other_author,
        )

    def create_author(self, username):
        user = get_user_model().objects.create_user(
            username=username,
            password='strong-test-password',
        )
        group, _ = Group.objects.get_or_create(name='Test Blog Authors')
        group.permissions.add(*Permission.objects.filter(
            content_type__app_label='myapp',
            codename__in=(
                'add_blogpost',
                'change_blogpost',
                'delete_blogpost',
                'view_blogpost',
            ),
        ))
        user.groups.add(group)
        return user

    def test_public_blog_lists_only_published_articles(self):
        response = self.client.get(reverse('blog'))

        self.assertContains(response, self.post.title)
        self.assertNotContains(response, self.draft.title)
        self.assertNotContains(response, self.other_post.title)

    def test_draft_detail_is_hidden_from_public(self):
        response = self.client.get(reverse('blog_article', args=[self.draft.slug]))

        self.assertEqual(response.status_code, 404)

    def test_author_login_page_is_available_and_authenticates(self):
        response = self.client.get(reverse('blog_login'))
        self.assertContains(response, 'Author <em>login.</em>')

        response = self.client.post(reverse('blog_login'), {
            'username': 'author',
            'password': 'strong-test-password',
        })

        self.assertRedirects(response, reverse('blog'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_create_blog_author_command_provisions_regular_author(self):
        password = 'Strong-New-Author-Password-489!'
        with (
            patch('builtins.input', side_effect=['new-author', 'author@example.com']),
            patch(
                'myapp.management.commands.create_blog_author.getpass',
                side_effect=[password, password],
            ),
        ):
            call_command('create_blog_author', stdout=StringIO())

        user = get_user_model().objects.get(username='new-author')
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertTrue(user.has_perm('myapp.add_blogpost'))
        self.assertTrue(user.has_perm('myapp.change_blogpost'))

    def test_anonymous_author_action_redirects_to_author_login(self):
        response = self.client.post(reverse('blog_create'), {
            'title': 'Unauthorized article',
            'excerpt': 'Summary',
            'body': 'Story',
        })

        self.assertRedirects(
            response,
            f'{reverse("blog_login")}?next={reverse("blog_create")}',
            fetch_redirect_response=False,
        )
        self.assertFalse(BlogPost.objects.filter(title='Unauthorized article').exists())

    def test_authenticated_user_without_author_permission_is_forbidden(self):
        user = get_user_model().objects.create_user(
            username='reader',
            password='strong-test-password',
        )
        self.client.force_login(user)

        response = self.client.post(reverse('blog_create'), {
            'title': 'Unauthorized article',
            'excerpt': 'Summary',
            'body': 'Story',
        })

        self.assertEqual(response.status_code, 403)
        self.assertFalse(BlogPost.objects.filter(title='Unauthorized article').exists())

    def test_non_superuser_author_can_publish_with_author_and_publisher(self):
        self.client.force_login(self.author)

        response = self.client.post(reverse('blog_create'), {
            'title': 'A new published article',
            'excerpt': 'A summary',
            'body': 'The complete story.',
            'published': 'on',
        })

        post = BlogPost.objects.get(title='A new published article')
        self.assertRedirects(response, reverse('blog'))
        self.assertTrue(post.published)
        self.assertIsNotNone(post.published_at)
        self.assertEqual(post.author, self.author)
        self.assertEqual(post.publisher, self.author)

    def test_author_sees_and_can_read_only_their_own_drafts(self):
        self.client.force_login(self.author)

        listing = self.client.get(reverse('blog'))
        own_draft = self.client.get(reverse('blog_article', args=[self.draft.slug]))
        another_draft = self.client.get(
            reverse('blog_article', args=[self.other_post.slug])
        )

        self.assertContains(listing, self.draft.title)
        self.assertNotContains(listing, self.other_post.title)
        self.assertEqual(own_draft.status_code, 200)
        self.assertEqual(another_draft.status_code, 404)

    def test_author_cannot_edit_or_delete_another_authors_post(self):
        self.client.force_login(self.author)

        edit_response = self.client.get(
            reverse('blog_edit', args=[self.other_post.slug])
        )
        delete_response = self.client.post(
            reverse('blog_delete', args=[self.other_post.slug])
        )

        self.assertEqual(edit_response.status_code, 404)
        self.assertEqual(delete_response.status_code, 404)
        self.assertTrue(BlogPost.objects.filter(pk=self.other_post.pk).exists())

    def test_author_can_edit_and_delete_their_own_post(self):
        self.client.force_login(self.author)
        edit_response = self.client.post(
            reverse('blog_edit', args=[self.post.slug]),
            {
                'title': self.post.title,
                'excerpt': 'Updated summary',
                'body': 'Updated story.',
                'published': 'on',
            },
        )
        self.assertRedirects(
            edit_response,
            reverse('blog_article', args=[self.post.slug]),
        )
        self.post.refresh_from_db()
        self.assertEqual(self.post.excerpt, 'Updated summary')
        self.assertEqual(self.post.author, self.author)

        delete_response = self.client.post(
            reverse('blog_delete', args=[self.post.slug])
        )
        self.assertRedirects(delete_response, reverse('blog'))
        self.assertFalse(BlogPost.objects.filter(pk=self.post.pk).exists())

    def test_django_admin_cannot_change_another_authors_post(self):
        admin_author = self.create_author('admin-author')
        admin_author.is_staff = True
        admin_author.save(update_fields=['is_staff'])
        self.assertTrue(admin_author.has_perm('myapp.change_blogpost'))
        own_post = BlogPost.objects.create(
            title='Admin author own article',
            excerpt='Owned article',
            body='Own content.',
            author=admin_author,
        )
        self.client.force_login(admin_author)

        own_response = self.client.get(
            reverse('admin:myapp_blogpost_change', args=[own_post.pk])
        )
        response = self.client.get(
            reverse('admin:myapp_blogpost_change', args=[self.other_post.pk])
        )

        self.assertEqual(own_response.status_code, 200)
        self.assertRedirects(response, reverse('admin:index'))

    def test_superuser_can_publish_article(self):
        user = get_user_model().objects.create_superuser(
            username='editor',
            email='editor@example.com',
            password='test-password',
        )
        self.client.force_login(user)

        response = self.client.post(reverse('blog_create'), {
            'title': 'A new published article',
            'excerpt': 'A summary',
            'body': 'The complete story.',
            'published': 'on',
        })

        post = BlogPost.objects.get(title='A new published article')
        self.assertRedirects(response, reverse('blog'))
        self.assertTrue(post.published)
        self.assertIsNotNone(post.published_at)
        self.assertEqual(post.publisher, user)
