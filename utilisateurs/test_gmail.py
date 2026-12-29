import base64
import json
from email import message_from_bytes
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.mail import EmailMultiAlternatives
from django.test import SimpleTestCase

from .services.gmail import GmailBackend, GmailError, SCOPE, access_token


class GmailTests(SimpleTestCase):
    @patch('utilisateurs.services.gmail.access_token', return_value='test')
    @patch('utilisateurs.services.gmail.requests.post')
    def test_send(self, post, token):
        post.return_value.status_code = 200
        mail = EmailMultiAlternatives('Sécurité', 'texte', to=['dest@example.org'])
        mail.attach_alternative('<p>texte</p>', 'text/html')
        self.assertEqual(GmailBackend().send_messages([mail]), 1)
        args = post.call_args.kwargs
        self.assertEqual(args['headers']['Authorization'], 'Bearer test')
        mime = message_from_bytes(base64.urlsafe_b64decode(args['json']['raw']))
        self.assertEqual(mime['To'], 'dest@example.org')
        self.assertEqual(len(mime.get_payload()), 2)
        post.return_value.status_code = 403
        with self.assertRaisesRegex(GmailError, '403'):
            GmailBackend().send_messages([mail])
        self.assertEqual(GmailBackend(fail_silently=True).send_messages([mail]), 0)

    @patch('utilisateurs.services.gmail.Credentials.refresh', autospec=True)
    def test_refresh(self, refresh):
        with TemporaryDirectory() as folder:
            client = Path(folder) / 'credentials.json'
            token = Path(folder) / 'token.json'
            client.write_text(json.dumps({'installed': {'client_id': 'test'}}))
            with self.settings(GMAIL_TOKEN_PATH=token, GMAIL_CREDENTIALS_PATH=client):
                with self.assertRaises(GmailError):
                    access_token()
                token.write_text(json.dumps(dict(client_id='test', client_secret='test',
                    scopes=[SCOPE], refresh_token='fake', token='old')))
                refresh.side_effect = lambda cred, request: setattr(cred, 'token', 'new')
                self.assertEqual(access_token(), 'new')
                self.assertEqual(json.loads(token.read_text())['token'], 'new')
