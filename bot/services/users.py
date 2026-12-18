# Copyright (c) 2026 Nazar Taran
from bot.models import User


async def load_user(user_id: int, username: str | None, first_name: str, last_name: str, language: str):
    profile = {'username': username, 'first_name': first_name, 'last_name': last_name}
    user, created = await User.objects.aget_or_create(user_id=user_id, defaults={**profile, 'language': language})
    if not created and not user.is_banned:
        changed = {k: v for k, v in profile.items() if getattr(user, k) != v}
        if changed:
            await User.objects.filter(pk=user.pk).aupdate(**changed)
            for field, value in changed.items():
                setattr(user, field, value)
    return user, created
