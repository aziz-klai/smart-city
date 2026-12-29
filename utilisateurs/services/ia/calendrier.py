from zoneinfo import ZoneInfo

TUNIS = ZoneInfo('Africa/Tunis')


def horaire_habituel(instant):
    local = instant.astimezone(TUNIS)
    jour = local.weekday()
    return jour != 6 and 7 <= local.hour < (12 if jour == 5 else 18)
