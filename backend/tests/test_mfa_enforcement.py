import json
import os
import sys
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(
    0,
    os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

import function_app


class MFAEnforcementTests(unittest.TestCase):

    def setUp(self):
        self.env = patch.dict(os.environ, {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
            "SUPABASE_SERVICE_ROLE_KEY": "test-service-key"
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_authentication(self, aal):
        claims = {
            "sub": "test-user-id",
            "role": "authenticated",
            "aal": aal
        }

        signing_key = MagicMock()
        signing_key.key = "test-public-key"

        jwt_patcher = patch.object(
            function_app.jwt,
            "decode",
            return_value=claims
        )
        jwks_patcher = patch.object(
            function_app,
            "PyJWKClient"
        )
        request_patcher = patch.object(
            function_app.urllib.request,
            "Request"
        )
        urlopen_patcher = patch.object(
            function_app.urllib.request,
            "urlopen"
        )

        jwt_patcher.start()
        jwks_mock = jwks_patcher.start()
        request_patcher.start()
        urlopen_mock = urlopen_patcher.start()

        self.addCleanup(jwt_patcher.stop)
        self.addCleanup(jwks_patcher.stop)
        self.addCleanup(request_patcher.stop)
        self.addCleanup(urlopen_patcher.stop)

        jwks_mock.return_value.get_signing_key_from_jwt.return_value = (
            signing_key
        )

        user_response = MagicMock()
        user_response.read.return_value = json.dumps({
            "id": "test-user-id"
        }).encode()
        user_response.__enter__.return_value = user_response
        user_response.__exit__.return_value = False

        factors_response = MagicMock()
        factors_response.read.return_value = json.dumps({
            "factors": [{
                "factor_type": "totp",
                "status": "verified"
            }]
        }).encode()
        factors_response.__enter__.return_value = factors_response
        factors_response.__exit__.return_value = False

        urlopen_mock.side_effect = [
            user_response,
            factors_response
        ]

        request = MagicMock()
        request.headers = {
            "Authorization": "Bearer test-token"
        }

        return function_app.authenticate_supabase_request(request)

    def test_aal1_is_rejected_when_mfa_is_verified(self):
        response = self.run_authentication("aal1")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            json.loads(response.get_body()),
            {
                "error": "Additional authentication required.",
                "code": "mfa_required"
            }
        )

    def test_aal2_is_allowed_when_mfa_is_verified(self):
        response = self.run_authentication("aal2")

        self.assertIsNone(response)


if __name__ == "__main__":
    unittest.main(verbosity=2)
