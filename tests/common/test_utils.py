
import unittest

from common import (
    extract_match,
    format_notification_message,
    get_value_from_path,
    insert_parts_after_key,
    is_valid_url,
    string_contains_ignore_case,
)


class TestUtils(unittest.TestCase):

    def test_get_value_from_path(self):
        data = {'a': {'b': {'c': 123}}}
        self.assertEqual(get_value_from_path(data, 'a.b.c'), 123)
        self.assertIsNone(get_value_from_path(data, 'a.x.c'))
        self.assertIsNone(get_value_from_path({}, 'a.b.c'))
        self.assertIsNone(get_value_from_path(data, 'a.b.c.d'))

    def test_extract_match(self):
        self.assertEqual(extract_match(r'Service=([^,]+)', 'Service=my-service,other'), 'my-service')
        self.assertIsNone(extract_match(r'Service=([^,]+)', 'Other=my-service'))
        self.assertEqual(extract_match(r'Service=([^,]+)', 'Other=my-service', default='default'), 'default')

    def test_string_contains_ignore_case(self):
        self.assertTrue(string_contains_ignore_case('error', 'this is an Error message'))
        self.assertFalse(string_contains_ignore_case('success', 'this is an Error message'))

    def test_string_contains_ignore_case_non_string_input(self):
        self.assertFalse(string_contains_ignore_case(123, 'a string'))
        self.assertFalse(string_contains_ignore_case('sub', None))
        self.assertFalse(string_contains_ignore_case(None, None))

    def test_format_notification_message(self):
        parts = [
            ('Key1', 'Value1'),
            'A simple string',
            ('Key2', 'Value2'),
        ]
        expected = "Key1: 【Value1】\nA simple string\nKey2: 【Value2】"
        self.assertEqual(format_notification_message(parts), expected)

        expected_bold = "<b>Key1</b>: 【Value1】\nA simple string\n<b>Key2</b>: 【Value2】"
        self.assertEqual(format_notification_message(parts, bold_keys=True), expected_bold)

    def test_format_notification_message_variations(self):
        parts = [
            ('▲ Up', 'Value1'),
            ('Message', 'This is the message'),
            ('URL', 'http://example.com'),
            {'a': 1}  # Non-str, non-tuple case
        ]
        expected = "▲ Up  Value1\nMessage: This is the message\nURL: http://example.com\n{\"a\": 1}"
        self.assertEqual(format_notification_message(parts), expected)

    def test_is_valid_url(self):
        self.assertTrue(is_valid_url('http://example.com'))
        self.assertTrue(is_valid_url('https://example.com/path'))
        self.assertFalse(is_valid_url('not a url'))
        self.assertFalse(is_valid_url(123))

    def test_is_valid_url_with_value_error(self):
        # urlparse can raise ValueError on malformed IPv6 literals
        self.assertFalse(is_valid_url('http://[::1'))



class TestInsertPartsAfterKey(unittest.TestCase):
    def setUp(self):
        self.original_parts = [("A", 1), ("B", 2), ("C", 3)]
        self.parts_to_insert = [("X", 98), ("Y", 99)]

    def test_insert_successfully(self):
        result = insert_parts_after_key(self.original_parts, self.parts_to_insert, "B")
        expected = [("A", 1), ("B", 2), ("X", 98), ("Y", 99), ("C", 3)]
        self.assertEqual(result, expected)

    def test_key_not_found_appends_to_end(self):
        result = insert_parts_after_key(self.original_parts, self.parts_to_insert, "Z")
        expected = [("A", 1), ("B", 2), ("C", 3), ("X", 98), ("Y", 99)]
        self.assertEqual(result, expected)

    def test_insert_after_first_key(self):
        result = insert_parts_after_key(self.original_parts, self.parts_to_insert, "A")
        expected = [("A", 1), ("X", 98), ("Y", 99), ("B", 2), ("C", 3)]
        self.assertEqual(result, expected)

    def test_insert_after_last_key(self):
        result = insert_parts_after_key(self.original_parts, self.parts_to_insert, "C")
        expected = [("A", 1), ("B", 2), ("C", 3), ("X", 98), ("Y", 99)]
        self.assertEqual(result, expected)

    def test_empty_parts_to_insert(self):
        result = insert_parts_after_key(self.original_parts, [], "B")
        self.assertEqual(result, self.original_parts)
        # Ensure it returns a copy
        self.assertNotEqual(id(result), id(self.original_parts))

    def test_empty_original_parts(self):
        result = insert_parts_after_key([], self.parts_to_insert, "A")
        self.assertEqual(result, self.parts_to_insert)


