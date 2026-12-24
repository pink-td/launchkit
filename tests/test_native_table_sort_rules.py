from unittest import TestCase

from tools import native_table_sort_rules as sort


class Sort(TestCase):
    def test_exact_decimal_descending_and_stable_native_ties(self):
        a=[('A','2.40'),('B','-3'),('C','2.4'),('D','10')]
        asc=(a[1],a[0],a[2],a[3])
        desc=(a[3],a[0],a[2],a[1])
        self.assertEqual(sort.order(a,col=1,direction='ascending'),asc)
        self.assertEqual(sort.order(a,col=1,direction='descending'),desc)
        p=sort.verify(a,desc,col=1,direction='descending')
        self.assertEqual(p['movedSlots'],(0,1,3))
        self.assertEqual(p['moves'][0],dict(before=3,after=0))
        self.assertEqual(p['basis'],'unitless-ascii-decimal')
        swapped=(a[3],a[2],a[0],a[1])
        self.assertIsNone(sort.verify(a,swapped,col=1,direction='descending'))

    def test_no_noop_changes_duplicates_or_ambiguous_numbers(self):
        a=[('A','1'),('B','2'),('C','3')]
        self.assertEqual(sort.order(a,col=1,direction='ascending'),tuple(a))
        self.assertIsNone(sort.verify(a,a,col=1,direction='ascending'))
        self.assertIsNone(sort.verify(a,a[::-1],col=1,direction='ascending'))
        for after in ([('C','3'),('B','2'),('Z','1')],a[:2],a+[('D','4')],a[:2]+[a[0]]):
            self.assertIsNone(sort.verify(a,after,col=1,direction='descending'))
        for v in ('1e2','1,200','1 USD','NaN','١','01',' 1'):
            x=a[:];x[0]=('A',v)
            self.assertIsNone(sort.order(x,col=1,direction='ascending'),v)
        self.assertIsNone(sort.order(a,col=True,direction='ascending'))
        self.assertIsNone(sort.order([{'row':row} for row in a],col=1,direction='ascending'))
