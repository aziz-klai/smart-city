from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from google_auth_oauthlib.flow import InstalledAppFlow

from utilisateurs.services.gmail import SCOPE, save_token


class Command(BaseCommand):
    help = 'Autoriser le compte expéditeur Gmail sur cet ordinateur.'

    def handle(self, **options):
        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(settings.GMAIL_CREDENTIALS_PATH), [SCOPE], autogenerate_code_verifier=True)
            if flow.client_type != 'installed':
                raise CommandError('Utiliser un client OAuth Application de bureau.')
            credentials = flow.run_local_server(
                host='127.0.0.1', port=0, timeout_seconds=180, prompt='consent',
                access_type='offline', authorization_prompt_message=None,
                success_message='Retour recu. Verifiez le resultat dans le terminal.')
            save_token(credentials)
        except CommandError:
            raise
        except Exception as error:
            raise CommandError(f'Autorisation Gmail impossible ({type(error).__name__}).') from None
        self.stdout.write('Autorisation Gmail enregistrée.')
