from django import template

register = template.Library()


@register.filter
def dt(valeur):
    """Montant en dinars avec séparateur de milliers : 50 000 DT."""
    return f'{int(valeur):,}'.replace(',', '\u202f') + '\u00a0DT'
