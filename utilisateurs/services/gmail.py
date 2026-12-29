import base64
import json
import os
import tempfile
from pathlib import Path
from threading import Lock

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

SCOPE = 'https://www.googleapis.com/auth/gmail.send'
URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send'
_lock = Lock()


class GmailError(Exception):
    pass


def save_token(credentials):
    path = settings.GMAIL_TOKEN_PATH
    if path.resolve() == settings.GMAIL_CREDENTIALS_PATH.resolve():
        raise GmailError('Séparer les fichiers client et jeton.')
    if not credentials.refresh_token:
        raise GmailError('Autorisation hors ligne manquante.')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode='w',
                                     encoding='utf-8', prefix='token.json.') as file:
        tmp = Path(file.name)
        try:
            file.write(credentials.to_json())
            file.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def access_token():
    with _lock:
        try:
            data = json.loads(settings.GMAIL_TOKEN_PATH.read_text(encoding='utf-8'))
            client = json.loads(settings.GMAIL_CREDENTIALS_PATH.read_text(encoding='utf-8-sig'))
            if data['client_id'] != client['installed']['client_id'] or data['scopes'] != [SCOPE]:
                raise ValueError()
            credentials = Credentials.from_authorized_user_info(data)
            if not credentials.valid:
                credentials.refresh(Request())
                save_token(credentials)
            return credentials.token
        except Exception:
            raise GmailError('Vérifier les fichiers OAuth et relancer manage.py autoriser_gmail.') from None


class GmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        count = 0
        for message in email_messages or ():
            if not message.recipients():
                continue
            try:
                mime = message.message()
                if not message.from_email:
                    del mime['From']
                if message.bcc:
                    mime['Bcc'] = ', '.join(message.bcc)
                raw = base64.urlsafe_b64encode(mime.as_bytes(linesep='\r\n')).decode('ascii')
                response = requests.post(
                    URL, headers={'Authorization': 'Bearer ' + access_token()},
                    json={'raw': raw}, timeout=settings.EMAIL_TIMEOUT, allow_redirects=False)
                if response.status_code != 200:
                    raise GmailError(f'Envoi refusé (HTTP {response.status_code}).')
                count += 1
            except GmailError:
                if not self.fail_silently:
                    raise
            except Exception:
                if not self.fail_silently:
                    raise GmailError('Échec de transmission Gmail.') from None
        return count
