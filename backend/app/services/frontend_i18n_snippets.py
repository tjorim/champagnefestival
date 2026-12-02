"""A handful of translated UI strings duplicated from ``frontend/messages/*.json``
for server-rendered pages (#992).

paraglide-js compiles the frontend's translations into the JS bundle at
build time; this backend process only has ``frontend/dist`` mounted in
production (the built shell and its hashed assets, not the ``messages/``
source files — see ``app.core.config.Settings.frontend_dist_path``), so
it cannot read the real translation files at runtime.

These four keys are duplicated here instead, kept deliberately small and
static (no interpolation, no pluralization). ``backend/tests/services/test_jsonld_service.py``
and ``backend/tests/routers/test_public_pages.py`` read the real
``frontend/messages/*.json`` files (available in this repo checkout at test
time, just not in the production container) and fail if any of these drift
from them — so an edit to the real translation without updating this file
breaks CI rather than silently going stale in the server-rendered output.
"""

from __future__ import annotations

from datetime import date

from app.core.vocabularies import Locale

FESTIVAL_NAME = "Champagnefestival"

WELCOME_SUBTITLE: dict[Locale, str] = {
    "nl": "Een viering van fijne champagne en gemeenschap",
    "en": "A celebration of fine champagne and community",
    "fr": "Une célébration du champagne fin et de la communauté",
}

FAQ_TITLE: dict[Locale, str] = {
    "nl": "Veelgestelde Vragen",
    "en": "Frequently Asked Questions",
    "fr": "Questions Fréquemment Posées",
}

SCHEDULE_TITLE: dict[Locale, str] = {
    "nl": "Programma",
    "en": "Schedule",
    "fr": "Programme",
}

# The archive of previous editions (#1803). Keys: `past_editions_title`, `past_editions_lead`,
# `producers_title`, `sponsors_title`, `sponsor_tier_*`, `edition_type_*` and the month names that
# `Intl.DateTimeFormat` gives the frontend.
PAST_EDITIONS_TITLE: dict[Locale, str] = {
    "nl": "Eerdere edities",
    "en": "Previous editions",
    "fr": "Éditions précédentes",
}

PAST_EDITIONS_LEAD: dict[Locale, str] = {
    "nl": "Een terugblik op eerdere edities van het Champagnefestival: data, locatie, programma en de producenten en sponsors die erbij waren.",
    "en": "A look back at earlier editions of the Champagnefestival: dates, venue, programme and the producers and sponsors who took part.",
    "fr": "Un retour sur les éditions précédentes du Champagnefestival : dates, lieu, programme, producteurs et sponsors présents.",
}

# The producers and participants overview (#1804). Keys: `participants_title`, `participants_lead` and
# `participants_role_*`.
PARTICIPANTS_TITLE: dict[Locale, str] = {
    "nl": "Producenten en sponsors",
    "en": "Producers and sponsors",
    "fr": "Producteurs et sponsors",
}

PARTICIPANTS_LEAD: dict[Locale, str] = {
    "nl": "De producenten en sponsors die op eerdere edities van het Champagnefestival aanwezig waren.",
    "en": "The producers and sponsors who took part in earlier editions of the Champagnefestival.",
    "fr": "Les producteurs et sponsors présents lors des éditions précédentes du Champagnefestival.",
}

# One appearance reads "producer", "main sponsor", "partner" and so on: `producer` and `sponsor` for
# the role, then the sponsor level when the lineup entry has one.
PARTICIPANT_ROLE_LABEL: dict[str, dict[Locale, str]] = {
    "producer": {"nl": "Producent", "en": "Producer", "fr": "Producteur"},
    "sponsor": {"nl": "Sponsor", "en": "Sponsor", "fr": "Sponsor"},
    "main": {"nl": "Hoofdsponsor", "en": "Main sponsor", "fr": "Sponsor principal"},
    "partner": {"nl": "Partner", "en": "Partner", "fr": "Partenaire"},
    "supporter": {"nl": "Steuner", "en": "Supporter", "fr": "Soutien"},
}

# The press mentions page (#1805). Keys: `news_title` (also `nav_news`) and `news_lead`.
NEWS_TITLE: dict[Locale, str] = {
    "nl": "In de pers",
    "en": "In the news",
    "fr": "Dans la presse",
}

NEWS_LEAD: dict[Locale, str] = {
    "nl": "Wat de pers over het Champagnefestival schreef. Elke vermelding leidt naar het artikel op de website van de uitgever.",
    "en": "What the press wrote about the Champagnefestival. Each mention links to the article on the publisher's own website.",
    "fr": "Ce que la presse a écrit sur le Champagnefestival. Chaque mention renvoie à l'article sur le site de l'éditeur.",
}

# The press kit page (#1806). Keys: `press_title` (also `nav_press`), `press_lead`, `press_contact` and
# `press_file_type_*`.
PRESS_TITLE: dict[Locale, str] = {
    "nl": "Persmap",
    "en": "Press kit",
    "fr": "Dossier de presse",
}

PRESS_LEAD: dict[Locale, str] = {
    "nl": "Logo's, beeldmateriaal en persteksten van het Champagnefestival om te downloaden.",
    "en": "Logos, artwork and press texts of the Champagnefestival to download.",
    "fr": "Logos, visuels et textes de presse du Champagnefestival à télécharger.",
}

PRESS_CONTACT: dict[Locale, str] = {
    "nl": "Vragen van de pers? Neem contact met ons op.",
    "en": "Press enquiries? Get in touch.",
    "fr": "Une question de la presse ? Contactez-nous.",
}

PRESS_FILE_TYPE_LABEL: dict[str, dict[Locale, str]] = {
    "image": {"nl": "Afbeelding", "en": "Image", "fr": "Image"},
    "pdf": {"nl": "PDF", "en": "PDF", "fr": "PDF"},
    "zip": {"nl": "ZIP-bestand", "en": "ZIP file", "fr": "Fichier ZIP"},
}

# The photo albums (#1807). Keys: `photos_title` (also `nav_photos`), `photos_lead`, `photos_removal`,
# `photos_privacy_note`, `photos_privacy_link`, `photos_all_albums`, `photos_edition_link`, `photos_count_one`,
# `photos_count_other` and `photos_alt_fallback`.
PHOTOS_TITLE: dict[Locale, str] = {
    "nl": "Foto's",
    "en": "Photos",
    "fr": "Photos",
}

PHOTOS_LEAD: dict[Locale, str] = {
    "nl": "Foto's van het Champagnefestival, per editie.",
    "en": "Photos of the Champagnefestival, by edition.",
    "fr": "Photos du Champagnefestival, par édition.",
}

PHOTOS_REMOVAL: dict[Locale, str] = {
    "nl": "Sta je op een foto en wil je dat we die verwijderen? Neem contact met ons op.",
    "en": "Are you in a photo and would you like us to remove it? Get in touch.",
    "fr": "Vous figurez sur une photo et souhaitez que nous la retirions ? Contactez-nous.",
}

PHOTOS_PRIVACY_NOTE: dict[Locale, str] = {
    "nl": "Deze foto's zijn tijdens het festival genomen. Wat we ermee doen, lees je in het privacybeleid.",
    "en": "These photos were taken at the festival. What we do with them is in the privacy policy.",
    "fr": "Ces photos ont été prises pendant le festival. Ce que nous en faisons figure dans la politique de confidentialité.",
}

PHOTOS_PRIVACY_LINK: dict[Locale, str] = {
    "nl": "Privacybeleid",
    "en": "Privacy policy",
    "fr": "Politique de confidentialité",
}

PHOTOS_ALL_ALBUMS: dict[Locale, str] = {
    "nl": "Alle albums",
    "en": "All albums",
    "fr": "Tous les albums",
}

PHOTOS_EDITION_LINK: dict[Locale, str] = {
    "nl": "Bekijk de editie",
    "en": "View the edition",
    "fr": "Voir l'édition",
}

PHOTOS_COUNT_ONE: dict[Locale, str] = {
    "nl": "{count} foto",
    "en": "{count} photo",
    "fr": "{count} photo",
}

PHOTOS_COUNT_OTHER: dict[Locale, str] = {
    "nl": "{count} foto's",
    "en": "{count} photos",
    "fr": "{count} photos",
}

PHOTOS_ALT_FALLBACK: dict[Locale, str] = {
    "nl": "Foto {number} van {album}",
    "en": "Photo {number} of {album}",
    "fr": "Photo {number} de {album}",
}

PRODUCERS_TITLE: dict[Locale, str] = {
    "nl": "Champagne Producenten",
    "en": "Champagne Producers",
    "fr": "Producteurs de Champagne",
}

SPONSORS_TITLE: dict[Locale, str] = {
    "nl": "Sponsors",
    "en": "Sponsors",
    "fr": "Sponsors",
}

SPONSOR_TIER_LABEL: dict[str, dict[Locale, str]] = {
    "main": {"nl": "Hoofdsponsors", "en": "Main sponsors", "fr": "Sponsors principaux"},
    "partner": {"nl": "Partners", "en": "Partners", "fr": "Partenaires"},
    "supporter": {"nl": "Steuners", "en": "Supporters", "fr": "Soutiens"},
}

EDITION_TYPE_LABEL: dict[str, dict[Locale, str]] = {
    "festival": {"nl": FESTIVAL_NAME, "en": FESTIVAL_NAME, "fr": FESTIVAL_NAME},
    "bourse": {"nl": "Beurs", "en": "Bourse", "fr": "Bourse"},
    "capsule_exchange": {"nl": "Capsule-uitwisseling", "en": "Capsule Exchange", "fr": "Échange de capsules"},
}

MONTH_NAME: dict[Locale, dict[str, str]] = {
    "nl": {
        "january": "januari",
        "february": "februari",
        "march": "maart",
        "april": "april",
        "may": "mei",
        "june": "juni",
        "july": "juli",
        "august": "augustus",
        "september": "september",
        "october": "oktober",
        "november": "november",
        "december": "december",
    },
    "en": {
        "january": "January",
        "february": "February",
        "march": "March",
        "april": "April",
        "may": "May",
        "june": "June",
        "july": "July",
        "august": "August",
        "september": "September",
        "october": "October",
        "november": "November",
        "december": "December",
    },
    "fr": {
        "january": "janvier",
        "february": "février",
        "march": "mars",
        "april": "avril",
        "may": "mai",
        "june": "juin",
        "july": "juillet",
        "august": "août",
        "september": "septembre",
        "october": "octobre",
        "november": "novembre",
        "december": "décembre",
    },
}


def past_edition_name(*, edition_type: str, month: str, year: int, locale: Locale) -> str:
    """The visitor-facing name of an edition: "Champagnefestival maart 2025". Mirrors `pastEditionName`
    in `frontend/src/lib/editions/pastEditionName.ts`."""
    label = EDITION_TYPE_LABEL.get(edition_type, EDITION_TYPE_LABEL["festival"])[locale]
    return f"{label} {MONTH_NAME[locale].get(month.strip().lower(), month)} {year}"


_MONTH_KEYS = tuple(MONTH_NAME["en"])


def format_date(day: date, locale: Locale) -> str:
    """ "8 maart 2025", in the visitor's language (the server fragment has no `Intl`)."""
    return f"{day.day} {MONTH_NAME[locale][_MONTH_KEYS[day.month - 1]]} {day.year}"


def format_date_range(start: date, end: date, locale: Locale) -> str:
    """ "7 – 9 maart 2025" within one month, otherwise both dates in full."""
    if start == end:
        return format_date(start, locale)
    if (start.year, start.month) == (end.year, end.month):
        month = MONTH_NAME[locale][_MONTH_KEYS[start.month - 1]]
        return f"{start.day} – {end.day} {month} {start.year}"
    return f"{format_date(start, locale)} – {format_date(end, locale)}"


_SIZE_UNITS = ("B", "KB", "MB", "GB")


def format_file_size(size: int, locale: Locale) -> str:
    """ "1.2 MB" / "1,2 MB": binary multiples, at most one decimal, as the browser's `Intl` prints it for the
    frontend's `formatFileSize`."""
    value = float(size)
    unit = 0
    while value >= 1024 and unit < len(_SIZE_UNITS) - 1:
        value /= 1024
        unit += 1
    text = f"{value:.0f}" if unit == 0 else f"{value:.1f}".rstrip("0").rstrip(".")
    return f"{text.replace('.', ',') if locale != 'en' else text} {_SIZE_UNITS[unit]}"


def photo_count_text(count: int, locale: Locale) -> str:
    """ "1 foto" / "12 foto's", as the frontend's `photos_count_one` and `photos_count_other` read."""
    return (PHOTOS_COUNT_ONE if count == 1 else PHOTOS_COUNT_OTHER)[locale].format(count=count)


def photo_alt_text(alt: str, album: str, number: int, locale: Locale) -> str:
    """The photo's own alt text, else "Foto 3 van <album>" (the frontend's `photos_alt_fallback`)."""
    return alt or PHOTOS_ALT_FALLBACK[locale].format(number=number, album=album)
