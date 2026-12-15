from django.contrib.auth.models import Group


def user_roles(request):
    # Переменные используются в шаблонах для показа пунктов меню роли пользователя.
    if not request.user.is_authenticated:
        return {}
    groups = set(request.user.groups.values_list('name', flat=True))
    return {
        'is_director': request.user.is_superuser or 'Директор' in groups,
        'is_logist': request.user.is_superuser or 'Логист' in groups,
        'is_operator': request.user.is_superuser or 'Оператор АЗС' in groups,
        'is_buhgalter': request.user.is_superuser or 'Бухгалтер' in groups,
    }
