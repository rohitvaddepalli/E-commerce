import tempfile
import shutil
from django.test import TestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from api.models import User, Store, Product, Settings

class MarketplaceAPITest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_check(self):
        res = self.client.get('/api/health')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data.get('status'), 'ok')

    def test_settings_public(self):
        res = self.client.get('/api/settings')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data.get('success'))
        self.assertIn('settings', res.data)

    def test_products_list_public(self):
        res = self.client.get('/api/products')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data.get('success'))
        self.assertIn('products', res.data)

    def test_featured_products(self):
        res = self.client.get('/api/products/featured')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data.get('success'))
        self.assertIn('products', res.data)

    def test_auth_register_and_login(self):
        # 1. Register customer
        reg_res = self.client.post('/api/auth/register', {
            'name': 'Test User',
            'email': 'testuser@example.com',
            'password': 'password123',
            'role': 'customer'
        }, format='json')
        self.assertEqual(reg_res.status_code, 201)
        self.assertTrue(reg_res.data.get('success'))
        self.assertIn('token', reg_res.data)
        token = reg_res.data['token']

        # 2. Get me with token
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        me_res = self.client.get('/api/auth/me')
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.data['user']['email'], 'testuser@example.com')

        # 3. Login with credentials
        self.client.credentials()  # clear header
        login_res = self.client.post('/api/auth/login', {
            'email': 'testuser@example.com',
            'password': 'password123'
        }, format='json')
        self.assertEqual(login_res.status_code, 200)
        self.assertTrue(login_res.data.get('success'))
        self.assertIn('token', login_res.data)

    def test_register_cannot_self_assign_admin(self):
        res = self.client.post('/api/auth/register', {
            'name': 'Attacker',
            'email': 'attacker@example.com',
            'password': 'password123',
            'role': 'admin'
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertNotEqual(res.data['user']['role'], 'admin')
        self.assertEqual(res.data['user']['role'], 'customer')

    def _auth_customer(self):
        user = User.objects.create(name='Uploader', email='uploader@example.com', role='customer')
        user.set_password('password123')
        user.save()
        login_res = self.client.post('/api/auth/login', {
            'email': 'uploader@example.com',
            'password': 'password123'
        }, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['token']}")

    def test_upload_rejects_disallowed_extension_and_mime(self):
        self._auth_customer()
        bad_file = SimpleUploadedFile('xss.html', b'<script>alert(1)</script>', content_type='text/html')
        res = self.client.post('/api/upload', {'file': bad_file}, format='multipart')
        self.assertEqual(res.status_code, 400)

        svg_file = SimpleUploadedFile('icon.svg', b'<svg></svg>', content_type='image/svg+xml')
        res_svg = self.client.post('/api/upload', {'file': svg_file}, format='multipart')
        self.assertEqual(res_svg.status_code, 400)

    def test_upload_rejects_oversized_file(self):
        self._auth_customer()
        oversized = SimpleUploadedFile('big.png', b'a' * (10 * 1024 * 1024 + 1), content_type='image/png')
        res = self.client.post('/api/upload', {'file': oversized}, format='multipart')
        self.assertEqual(res.status_code, 400)

    def test_upload_signature_rejects_disallowed_mime(self):
        self._auth_customer()
        res = self.client.get('/api/upload/signature?type=text/html')
        self.assertEqual(res.status_code, 400)

    def test_upload_allows_valid_image(self):
        self._auth_customer()
        tmp_media = tempfile.mkdtemp()
        try:
            with override_settings(MEDIA_ROOT=tmp_media):
                valid_png = SimpleUploadedFile('photo.png', b'\x89PNG\r\n\x1a\n', content_type='image/png')
                res = self.client.post('/api/upload', {'file': valid_png}, format='multipart')
                self.assertEqual(res.status_code, 200)
                self.assertTrue(res.data.get('success'))
                self.assertEqual(len(res.data['files']), 1)
        finally:
            shutil.rmtree(tmp_media, ignore_errors=True)
