"""A free-text proof cannot promote empty readouts as product outcomes."""
import unittest
from unittest.mock import patch
from PIL import Image
from tools import offline_trial as trial


class VisibleResultTest(unittest.TestCase):
    def test_zero_readouts_are_not_business_outcomes(self):
        box=(290,170,180,40)
        ready=[('Ready for your input',box)]
        control={'visible':[ready,ready,ready]}
        action=[{'row':{'box':[40,60,80,40]},'op':'click','value':''}]
        with patch.object(trial,'stable_pixels',return_value=Image.new('L',(400,250),255)):
            for label in ('0','0%','+0.00 %','00:00','00:00:00'):
                with self.subTest(label=label):
                    result={'visible':[ready,[(label,box)],[(label,box)]]}
                    self.assertIsNone(trial.verify_text(control,result,result,action)[0])
            worked={'visible':[ready,[('Showing matching entries',box)],[('Showing matching entries',box)]]}
            self.assertEqual(trial.verify_text(control,worked,worked,action)[0]['matched'],['Showing matching entries'])
