from django import template

register = template.Library()


@register.filter
def status_badge(status):
    mapping = {
        "never": "secondary",
        "unchanged": "success",
        "changed": "danger",
        "missing": "warning",
        "error": "danger",
    }
    return mapping.get(status, "secondary")


@register.filter
def result_badge(result):
    mapping = {
        "unchanged": "success",
        "changed": "danger",
        "missing": "warning",
        "error": "danger",
    }
    return mapping.get(result, "secondary")


@register.filter
def short_hash(value, length=16):
    if not value:
        return "-"
    value = str(value)
    if len(value) <= length:
        return value
    return value[:length] + "…"
