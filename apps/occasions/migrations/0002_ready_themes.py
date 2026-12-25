"""The ready-made themes, all switched OFF: deploying this changes nothing on the website.

Ramadan and the two Eids have no days filled in, because they move every year and Egypt
announces them by moon sighting. The admin either gives them days or just switches them on
and off by hand.
"""

import datetime

from django.db import migrations

READY = [
    {
        "name": ("Christmas", "الكريسماس"), "decoration": "christmas", "colour": "#b3262e", "effect": "snow",
        "starts_on": datetime.date(2026, 12, 20), "ends_on": datetime.date(2027, 1, 7), "repeats_yearly": True,
        "greeting": ("Merry Christmas", "عيد ميلاد مجيد"),
        "message": ("Warm wishes from everyone at Software House Solutions.", "أطيب الأمنيات من كل فريق سوفت وير هاوس."),
    },
    {
        "name": ("New Year", "رأس السنة"), "decoration": "lights", "colour": "#9a6b12", "effect": "confetti",
        "starts_on": datetime.date(2026, 12, 31), "ends_on": datetime.date(2027, 1, 1), "repeats_yearly": True,
        "greeting": ("Happy New Year", "كل عام وأنتم بخير"),
        "message": ("Wishing you a year of growth and good business.", "نتمنى لكم عامًا مليئًا بالنجاح والرزق."),
    },
    {
        "name": ("Ramadan", "رمضان"), "decoration": "ramadan", "colour": "#5b3a9e", "effect": "stars",
        "greeting": ("Ramadan Kareem", "رمضان كريم"),
        "message": ("Wishing you and your family a blessed month.", "أعاده الله عليكم وعلى أسركم بالخير واليمن والبركات."),
    },
    {
        "name": ("Eid al-Fitr", "عيد الفطر"), "decoration": "eid", "colour": "#0f766e", "effect": "balloons",
        "greeting": ("Eid Mubarak", "عيد فطر مبارك"),
        "message": ("Wishing you a joyful Eid with those you love.", "كل عام وأنتم وأحبابكم بخير وسعادة."),
    },
    {
        "name": ("Eid al-Adha", "عيد الأضحى"), "decoration": "adha", "colour": "#3f7d20", "effect": "none",
        "greeting": ("Eid al-Adha Mubarak", "عيد أضحى مبارك"),
        "message": ("Wishing you and your family a blessed Eid.", "كل عام وأنتم بخير، وتقبل الله منا ومنكم."),
    },
]


def create_ready_themes(apps, schema_editor):
    OccasionTheme = apps.get_model("occasions", "OccasionTheme")
    if OccasionTheme.objects.exists():
        return
    for theme in READY:
        fields = dict(theme)
        for name in ("name", "greeting", "message"):
            english, arabic = fields.pop(name)
            fields |= {name: english, f"{name}_en": english, f"{name}_ar": arabic}
        OccasionTheme.objects.create(is_active=False, **fields)


class Migration(migrations.Migration):
    dependencies = [("occasions", "0001_initial")]

    operations = [migrations.RunPython(create_ready_themes, migrations.RunPython.noop)]
