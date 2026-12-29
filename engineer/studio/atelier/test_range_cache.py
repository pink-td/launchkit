from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from projector import scene_key,cached_range,sha,digest,save


class RangeCache(TestCase):
    def test_dependency_footprint(self):
        scenes=[dict(id=i,start=i*30,end=i*30+30,events=[dict(id=i)]) for i in range(3)]
        p=dict(scenes=scenes,clips=[[0,30,0,1],[30,60,1,2],[60,90,2,3]],
               actorTracks=[dict(start=27,end=34,source="texture")],
               sourceJoins=[dict(first=25,last=33,events=[0,1])],details={})
        def keys():
            return [scene_key(p,s,"program","raw") for s in scenes]
        def changed(mutate,expected):
            before=keys()
            mutate()
            self.assertEqual([i for i,(a,b) in enumerate(zip(before,keys())) if a!=b],expected)
        changed(lambda:p["actorTracks"][0].update(source="new"),[0,1])
        changed(lambda:p["details"].update({"1":[42]}),[0,1])
        changed(lambda:p["clips"][2].__setitem__(2,2.1),[2])
        changed(lambda:p.update(paths={"2":{"camera":"locked"}}),[2])
        changed(lambda:p["paths"].update({"1":{"camera":"locked"}}),[0,1])
        changed(lambda:scenes[2].update(attention=dict(readFrames=16,focus="result")),[2])
        changed(lambda:scenes[2]["attention"].update(readFrames=22),[2])
        changed(lambda:scenes[2]["attention"].update(focus="input"),[2])
        changed(lambda:p.update(seed=33),[0,1,2])
        changed(lambda:p.update(titleReview="clean"),[0,1,2])

    def test_invalid_trace_or_movie_misses(self):
        with TemporaryDirectory() as tmp:
            movie=Path(tmp)/"m.mp4"
            trace=movie.with_suffix(".json")
            movie.write_bytes(b"video")
            rows=[dict(i=2),dict(i=3)]
            save(trace,dict(width=960,sha=sha(movie),frames=rows,logHash=digest(rows)))
            self.assertTrue(cached_range(movie,trace,2,4,960))
            self.assertFalse(cached_range(movie,trace,2,4,960,dict(fonts="other")))
            self.assertFalse(cached_range(movie,trace,2,4,640))
            self.assertFalse(cached_range(movie,trace,1,3,960))
            movie.write_bytes(b"edited")
            self.assertFalse(cached_range(movie,trace,2,4,960))
            movie.write_bytes(b"video")
            save(trace,dict(width=960,sha=sha(movie),frames=rows,logHash="stale"))
            self.assertFalse(cached_range(movie,trace,2,4,960))
            trace.write_text("{")
            self.assertFalse(cached_range(movie,trace,2,4,960))

    def test_archived_inputs_never_read_latest_or_guess_an_ambiguous_parent(self):
        import sqlite3
        from review_export import linked_input
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table versions(hash,scope,content,parents)")
        db.executemany("insert into versions values(?,?,?,?)",[
            ("a","take",'{"raw":"first"}',"{}"),
            ("b","take",'{"raw":"second"}',"{}"),
            ("c","scene","{}",'{"take":"a"}'),
            ("d","scene","{}",'{"take":"b"}')])
        self.assertEqual(linked_input(db,{"scene":"c"},"take"),{"raw":"first"})
        self.assertEqual(linked_input(db,{"scene":"c"},"unknown"),{})
        for parents in ({"x":"c","y":"d"},{"x":"missing"}):
            with self.assertRaises(ValueError):
                linked_input(db,parents,"take")
