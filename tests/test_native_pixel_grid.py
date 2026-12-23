import unittest

from tools import native_pixel_grid as grid


class Page:
    url='https://preview.invalid/index.htm'
    def __init__(self):
        self.mouse=self
        self.events=[]
        self.pitch=4
        self.sel=0
        self.cover=False
        self.layer=False
        self.tie=False
        self.dirty=False
        self.palette=False
        self.color_value=None
        self.art='00000000'*256

    def evaluate(self,src,arg=None):
        if src==grid.HIT:
            return not self.cover and arg['key']==('id:overlay' if self.layer else 'id:art')
        if self.layer and self.dirty and not (arg or {}).get('transient'):return None
        return dict(kind=grid.TAG,key='id:art',stamp=11,size=[16,16],
                    box=[40,40,self.pitch*16,self.pitch*16],inputBox=[40,40,self.pitch*16,self.pitch*16],
                    inputKey='id:overlay' if self.layer else 'id:art',rgba=self.art,
                    pencil=dict(id='id:pencil',box=[4,4,24,24],active=False),
                    color=dict(id='id:color',box=[4,40,24,24]) if self.palette else None,
                    zoom=dict(id='id:zoom',index=self.sel,factor=self.pitch,
                              options=[dict(index=1,factor=8),dict(index=2,factor=16 if self.tie else 12)]))

    def locator(self,sel):
        assert sel in ('#zoom','#color')
        return self

    def fill(self,value,timeout):
        self.color_value=value
        self.events.append(('swatch',value))

    def input_value(self,timeout):
        return self.color_value

    def select_option(self,index,timeout):
        self.sel=index
        self.pitch=16 if self.tie else 12
        self.events.append(('zoom',index))

    def move(self,x,y):
        self.events.append(('hover',x,y))
        if self.layer:self.dirty=(x,y)!=(2,2)
    def click(self,x,y):self.events.append(('click',x,y))


class Transport(unittest.TestCase):
    def test_patterns_native_centers_and_blocked_target(self):
        outline=grid.cells([16,16],'grid:outline')
        accent=grid.cells([16,16],'grid:accent')
        self.assertEqual(len(outline),12)
        self.assertFalse(set(outline)&set(accent))
        p=Page();row,=grid.candidate_rows(p)
        self.assertEqual(grid.prepare(p,row,zoom=True)['box'],[40,40,192,192])
        grid.perform(p,row,'grid:outline',control=True)
        self.assertEqual(p.events[:2],[('zoom',2),('click',16,16)])
        self.assertEqual(p.events[2:], [('hover',40+(x+.5)*12,40+(y+.5)*12) for x,y in outline])
        p.cover=True
        with self.assertRaises(grid.PixelGridRejected):
            grid.perform(p,row,'grid:accent')
        self.assertEqual(len(p.events),2+len(outline))

    def test_overlay_target_preserves_art_key_and_clears_before_readback(self):
        p=Page();p.layer=True
        row,=grid.candidate_rows(p)
        self.assertEqual((row['pixelGridKey'],row['pixelGridInputKey']),('id:art','id:overlay'))
        output=grid.perform(p,row,'grid:outline',control=True)
        self.assertEqual(output['inputKey'],'id:overlay')
        self.assertEqual(p.events[-1],('hover',2,2))
        self.assertIsNotNone(grid.observe(p))
        p.dirty=True
        self.assertIsNone(grid.observe(p))
        p=Page();p.tie=True
        row,=grid.candidate_rows(p)
        self.assertEqual(grid.prepare(p,row,zoom=True)['zoom']['factor'],16)

    def test_empty_checkerboard_must_be_exact_and_neutral(self):
        def checker(even,odd):
            return ''.join(odd if (y+x)%2 else even for y in range(16) for x in range(16))
        valid=checker('a0a0a1ff','d0d0d0ff')
        cases=[(valid,True),('00000000'*256,True),(valid[:80]+'d0d0d0ff'+valid[88:],False),
               (checker('a0a0a1ff','d0d0d000'),False),(checker('a0a0a1ff','e0a0aaff'),False),
               (checker('a0a0a0ff','a1a1a1ff'),False)]
        for rgba,expected in cases:
            self.assertIs(grid.blank_grid([16,16],rgba),expected)

    def test_native_contrasting_accent_setup_does_not_draw(self):
        p=Page();p.palette=True
        dot=['00000000']*256
        for x,y in grid.cells([16,16],'grid:outline'):dot[y*16+x]='ff5a36ff'
        p.art=''.join(dot)
        row,=grid.candidate_rows(p)
        grid.prepare(p,row,probe='grid:accent')
        self.assertEqual(p.events,[('click',16,16),('swatch','#18c6ff')])
        grid.perform(p,row,'grid:accent',control=True)
        self.assertEqual(len([e for e in p.events if e[0]=='swatch']),1)
        self.assertEqual(len([e for e in p.events if e[0]=='click']),1)
