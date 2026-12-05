"""Live HTTP checks. Start the backend before running this file."""
import json
import os
import unittest
from urllib.request import Request, urlopen

class HealthTest(unittest.TestCase):
    def test_health_and_cors(self):
        for origin in ('http://localhost:5173', 'http://127.0.0.1:5173'):
            with self.subTest(origin=origin):
                base_url = os.environ.get('RULEPILOT_TEST_API_URL', 'http://127.0.0.1:8000')
                request = Request(base_url.rstrip('/') + '/api/health', headers={'Origin': origin})
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers['Access-Control-Allow-Origin'], origin)
                    self.assertEqual(json.load(response), {'status': 'ok', 'service': 'RulePilot API', 'version': '0.1.0'})

if __name__ == '__main__':
    unittest.main()
