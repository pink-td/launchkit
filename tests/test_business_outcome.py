import unittest

from tools.business_outcome import bound


class NativeOutcomeTest(unittest.TestCase):
    def test_metadata_novelty_does_not_license_a_business_claim(self):
        self.assertFalse(bound(None))
        self.assertFalse(bound({"kind":"native-text","key":"axis-month","afterSig":"September"}))
        self.assertFalse(bound({"kind":"svg","key":"","afterSig":"a"}))
        self.assertFalse(bound({"kind":"native-field","key":"date-output"}))
        self.assertTrue(bound({"kind":"native-calendar","key":"verified-native-event","afterSig":"a"*64}))
        self.assertTrue(bound({"kind":"native-field","key":"verified-native-output","afterSig":"b"*64}))
