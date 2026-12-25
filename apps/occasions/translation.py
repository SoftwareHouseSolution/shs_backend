from modeltranslation.translator import TranslationOptions, register

from .models import OccasionTheme


@register(OccasionTheme)
class OccasionThemeTranslation(TranslationOptions):
    fields = ("name", "greeting", "message", "button_label")
