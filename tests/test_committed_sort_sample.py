from unittest import TestCase
from zipfile import ZipInfo
from tools.committed_sort_sample import select

CSV=b'Item,Score\nAmber,3\nCedar,1\nBirch,2\n'
DOC=b'[Sample CSV](examples/items.csv)\n'


class Snapshot:
    def __init__(self,data=None):
        self.data=data or {'README.md':DOC,'examples/items.csv':CSV}
        self.files={path:ZipInfo(path) for path in self.data}
        for path,p in self.files.items():p.file_size=len(self.data[path])
        self.calls=[]
    def peek(self,path,limit):
        self.calls.append(path)
        return self.data[path][:limit]


class Selection(TestCase):
    def test_documented_anonymous_unique_unsorted_and_typed_binding(self):
        snap=Snapshot();sample=select(snap)
        self.assertEqual(sample['buffer'],CSV)
        self.assertEqual(snap.calls,['README.md','examples/items.csv'])
        self.assertEqual(sample['rows'][1],['Cedar','1'])
        changed=select(Snapshot({'README.md':DOC+b'\n','examples/items.csv':CSV}))
        self.assertNotEqual(sample['bindingSha256'],changed['bindingSha256'])
        for bad in (
            {'README.md':DOC+b'[Demo CSV](second.csv)\n','examples/items.csv':CSV,'second.csv':CSV},
            {'README.md':DOC.replace(b'examples/',b'../'),'examples/items.csv':CSV},
            {'README.md':DOC+DOC,'examples/items.csv':CSV},
            {'README.md':b'\x60\x60\x60\n'+DOC+b'\x60\x60\x60\n','examples/items.csv':CSV},
            {'README.md':DOC,'examples/items.csv':CSV.replace(b'Amber,3',b'Amber,=3')},
            {'README.md':DOC,'examples/items.csv':CSV.replace(b'Amber,3',b'John Smith,3')},
        ):
            self.assertIsNone(select(Snapshot(bad)))
        snap=Snapshot();snap.files['examples/items.csv'].create_system=3
        snap.files['examples/items.csv'].external_attr=0o120777<<16
        self.assertIsNone(select(snap))

    def test_actual_validated_snapshot_uses_rooted_zip_member_names(self):
        from io import BytesIO
        from zipfile import ZipFile
        from tools.offline_trial import Snapshot as ArchiveSnapshot
        rev='a'*40
        archive=BytesIO()
        with ZipFile(archive,'w') as z:
            z.writestr('items-'+rev+'/README.md',DOC)
            z.writestr('items-'+rev+'/examples/items.csv',CSV)
        archive.seek(0)
        snap=ArchiveSnapshot(archive,'example/items',rev)
        try:
            self.assertEqual(snap.files['examples/items.csv'].filename,'items-'+rev+'/examples/items.csv')
            picked=select(snap)
            self.assertIsNotNone(picked)
            self.assertEqual((picked['archivePath'],picked['buffer']),('examples/items.csv',CSV))
            snap.files['examples/items.csv'].orig_filename='items-'+rev+'/examples/different.csv'
            self.assertIsNone(select(snap))
        finally:
            snap.z.close()

    def test_unrelated_indexed_csv_members_are_never_read(self):
        snap=Snapshot({'README.md':DOC,'examples/items.csv':CSV,'other/secret.csv':b'not admissible'})
        picked=select(snap)
        self.assertIsNotNone(picked)
        self.assertEqual(picked['archivePath'],'examples/items.csv')
        self.assertEqual(snap.calls,['README.md','examples/items.csv'])
