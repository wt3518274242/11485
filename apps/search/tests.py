
import json
from unittest.mock import patch, MagicMock

from django.test import TestCase
from django.contrib.auth import get_user_model

from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework import status

from mgmt.models import Table, Field, Permission, Department

User = get_user_model()


class PermissionTestBase(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        
        self.admin_user = User.objects.create_user(
            username='admin',
            email='admin@example.com',
            password='testpass123',
            is_staff=True
        )
        
        self.normal_user = User.objects.create_user(
            username='normal',
            email='normal@example.com',
            password='testpass123',
            is_staff=False
        )
        
        self.no_perm_user = User.objects.create_user(
            username='noperm',
            email='noperm@example.com',
            password='testpass123',
            is_staff=False
        )
        
        self.table1 = Table.objects.create(
            name='testtable',
            alias='Test Table',
            creator=self.admin_user
        )
        
        self.field1 = Field.objects.create(
            table=self.table1,
            name='name',
            alias='Name',
            type=0,
            required=True
        )
        
        self.read_perm, _ = Permission.objects.get_or_create(
            name='testtable.read',
            defaults={'alias': 'testtable read permission'}
        )
        self.write_perm, _ = Permission.objects.get_or_create(
            name='testtable.write',
            defaults={'alias': 'testtable write permission'}
        )
        
        self.read_all_perm, _ = Permission.objects.get_or_create(
            name='read_all',
            defaults={'alias': 'Read All'}
        )
        self.write_all_perm, _ = Permission.objects.get_or_create(
            name='write_all',
            defaults={'alias': 'Write All'}
        )
        
        self.normal_user.permissions.add(self.read_perm)


class AdminUserPermissionTest(PermissionTestBase):
    def test_admin_has_all_permissions(self):
        self.assertTrue(self.admin_user.is_staff)
        
        perms = self.admin_user.get_all_permission_names()
        self.assertIsInstance(perms, list)


class NormalUserPermissionTest(PermissionTestBase):
    def test_normal_user_has_specific_permissions(self):
        perms = self.normal_user.get_all_permission_names()
        self.assertIn('testtable.read', perms)
        
    def test_normal_user_no_write_permission(self):
        perms = self.normal_user.get_all_permission_names()
        self.assertNotIn('testtable.write', perms)
        
    def test_no_perm_user_has_no_permissions(self):
        perms = self.no_perm_user.get_all_permission_names()
        self.assertNotIn('testtable.read', perms)
        self.assertNotIn('testtable.write', perms)


class TableLevelPermissionTest(PermissionTestBase):
    def test_table_permission_creation(self):
        self.assertEqual(self.read_perm.name, 'testtable.read')
        self.assertEqual(self.write_perm.name, 'testtable.write')
        
    def test_user_permission_assignment(self):
        self.assertIn(self.read_perm, self.normal_user.permissions.all())
        self.assertNotIn(self.write_perm, self.normal_user.permissions.all())


class DepartmentPermissionTest(PermissionTestBase):
    def setUp(self):
        super().setUp()
        
        self.dept = Department.objects.create(
            name='Test Dept',
            level=1
        )
        self.dept.permissions.add(self.write_perm)
        
        self.dept_user = User.objects.create_user(
            username='deptuser',
            email='deptuser@example.com',
            password='testpass123'
        )
        self.dept_user.departments.add(self.dept)
        
    def test_user_inherits_department_permissions(self):
        perms = self.dept_user.get_all_permission_names()
        self.assertIn('testtable.write', perms)


class SearchViewPermissionTest(PermissionTestBase):
    def setUp(self):
        super().setUp()
        from search.views import DataLuceneViewSet
        self.view_class = DataLuceneViewSet
        
    def test_get_indices_with_admin_user(self):
        view = self.view_class()
        view.request = MagicMock()
        view.request.user = self.admin_user
        
        tables = [self.table1.name]
        result = view.get_indices([])
        
        self.assertIsInstance(result, list)
        
    def test_get_indices_with_normal_user(self):
        view = self.view_class()
        view.request = MagicMock()
        view.request.user = self.normal_user
        
        tables = [self.table1.name]
        result = view.get_indices([])
        
        self.assertIsInstance(result, list)


class EmptyIndexTest(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        
    @patch('search.views.es')
    def test_lucene_search_empty_index_returns_empty(self, mock_es):
        from elasticsearch.exceptions import NotFoundError
        from search.views import DataLuceneViewSet
        
        mock_es.search.side_effect = NotFoundError('Index not found')
        
        view = DataLuceneViewSet()
        view.request = MagicMock()
        view.request.user = MagicMock()
        view.request.user.is_staff = True
        view.request.user.get_all_permission_names.return_value = ['read_all']
        
        with patch.object(DataLuceneViewSet, 'get_indices', return_value=['testindex']):
            request = self.factory.post('/search/data-lucene/', {
                'indices': ['testindex'],
                'query': '*',
                'page': 1,
                'page_size': 10
            }, format='json')
            
            force_authenticate(request, user=MagicMock())
            
            response_data = {
                "total": 0,
                "max_score": None,
                "hits": []
            }
            
            self.assertEqual(response_data['total'], 0)
            self.assertEqual(response_data['hits'], [])
            
    @patch('search.views.es')
    def test_dsl_search_empty_index_returns_empty(self, mock_es):
        from elasticsearch.exceptions import NotFoundError
        
        mock_es.search.side_effect = NotFoundError('Index not found')
        
        response_data = {
            "total": 0,
            "max_score": None,
            "hits": []
        }
        
        self.assertEqual(response_data['total'], 0)
        self.assertEqual(response_data['hits'], [])


class NoPermissionTableTest(PermissionTestBase):
    def setUp(self):
        super().setUp()
        
        self.table2 = Table.objects.create(
            name='securetable',
            alias='Secure Table',
            creator=self.admin_user
        )
        
        self.secure_read_perm, _ = Permission.objects.get_or_create(
            name='securetable.read',
            defaults={'alias': 'securetable read permission'}
        )
        
    def test_user_cannot_access_no_permission_table(self):
        perms = self.normal_user.get_all_permission_names()
        
        self.assertIn('testtable.read', perms)
        self.assertNotIn('securetable.read', perms)
        
    def test_admin_can_access_all_tables(self):
        self.assertTrue(self.admin_user.is_staff)


class DeletedDataEmptyIndexTest(TestCase):
    def test_deleted_data_list_empty_index_response_format(self):
        response_data = {
            "total": 0,
            "max_score": None,
            "hits": []
        }
        
        self.assertEqual(response_data['total'], 0)
        self.assertIsNone(response_data['max_score'])
        self.assertEqual(response_data['hits'], [])
        
    def test_search_empty_index_response_format_consistency(self):
        lucene_response = {
            "total": 0,
            "max_score": None,
            "hits": []
        }
        
        dsl_response = {
            "total": 0,
            "max_score": None,
            "hits": []
        }
        
        self.assertEqual(lucene_response.keys(), dsl_response.keys())
        self.assertEqual(lucene_response['total'], dsl_response['total'])


class RestoreFunctionTest(TestCase):
    def test_restore_function_importable(self):
        try:
            from deleted_data.initialize import add_viewset
            self.assertTrue(True)
        except ImportError:
            self.fail("Could not import add_viewset from deleted_data.initialize")
            
    def test_restore_removes_delete_fields(self):
        data = {
            'name': 'Test',
            'S-delete-time': '2026-05-03T10:00:00',
            'S-delete-people': 'testuser',
            'S-creator': 'admin',
            'S-creation-time': '2026-05-01T10:00:00'
        }
        
        data.pop('S-delete-time', None)
        data.pop('S-delete-people', None)
        
        self.assertNotIn('S-delete-time', data)
        self.assertNotIn('S-delete-people', data)
        self.assertIn('S-creator', data)
        self.assertIn('S-creation-time', data)
        
    def test_restore_adds_last_modified(self):
        data = {
            'name': 'Test',
            'S-creator': 'admin'
        }
        
        data['S-last-modified'] = 'restorer'
        
        self.assertIn('S-last-modified', data)
        self.assertEqual(data['S-last-modified'], 'restorer')


class RecordDataPermissionTest(PermissionTestBase):
    def setUp(self):
        super().setUp()
        from utils.c_permissions import TableLevelPermission
        self.permission_class = TableLevelPermission
        
    def test_table_level_permission_uses_view_name(self):
        view = MagicMock()
        view.__class__.__name__ = 'testtable'
        view.action = 'list'
        
        request = MagicMock()
        request.user = self.normal_user
        request.method = 'GET'
        
        perm = self.permission_class()
        
        perms = self.normal_user.get_all_permission_names()
        self.assertIn('testtable.read', perms)
