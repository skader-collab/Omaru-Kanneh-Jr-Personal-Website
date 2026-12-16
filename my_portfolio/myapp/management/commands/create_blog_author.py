from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Create a non-superuser account with blog author permissions.'

    def handle(self, *args, **options):
        User = get_user_model()
        username = input('Username: ').strip()
        email = input('Email: ').strip()
        if not username:
            raise CommandError('Username cannot be empty.')
        if User.objects.filter(username=username).exists():
            raise CommandError(f'User "{username}" already exists.')

        user = User(username=username, email=email)
        password = getpass('Password: ')
        confirmation = getpass('Password (again): ')
        if password != confirmation:
            raise CommandError('The passwords did not match.')
        try:
            validate_password(password, user)
        except ValidationError as error:
            raise CommandError(str(error)) from error
        user.set_password(password)
        user.save()

        group, _ = Group.objects.get_or_create(name='Blog Authors')
        permissions = Permission.objects.filter(
            content_type__app_label='myapp',
            codename__in=(
                'add_blogpost',
                'change_blogpost',
                'delete_blogpost',
                'view_blogpost',
            ),
        )
        group.permissions.add(*permissions)
        user.groups.add(group)
        self.stdout.write(self.style.SUCCESS(
            f'Created blog author "{username}". Sign in at /blog/login/.'
        ))
