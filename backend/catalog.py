"""Designed scenes and original scores. IDs are stable across exports."""
THEMES={
# surface, ink, accent, reflected light, scenography
'paper':'ffffff 15141a e33b23 ffd9bf 留白纸艺',
'alloy':'d4d4d8 18181d 5b417f fcf6ed 钛金属',
'eclipse':'090909 f7f6f1 f3b957 72312c 黑金剧场',
'lens':'e3f5f4 092923 086a58 9acada 液态玻璃',
'sorbet':'ffedf2 301128 b51554 e3b5ff 糖果光谱',
'carbon':'151718 f5f5ef c7fc66 43564d 石墨机械',
'linen':'f8edd6 392117 a43715 f9b872 暖调工作室',
'laser':'0c071d fbf8ff c6a5ff 7227c7 极光粒子',
'plot':'ecf3ee 0a2f2b 007465 88ccbb 工程制图',
'signal':'161412 ffffff ff663a 6e2110 高反差丝印',
'silk':'26051b fff4f6 ffaa9c a22a4b 绸缎流体',
'jade':'061e1f f1fffa 75ffcb 0e9385 深海翡翠'}
SETS=[
'百叶 纸拱 折面 环窗 纸卷','拉丝 镜环 沟槽 铝箔 斜切','日冕 星尘 追光 地平 日蚀',
'透镜 棱镜 雨滴 波纹 玻璃砖','桃云 彩带 彩虹 光斑 花瓣','蜂巢 斜纹 胶囊 齿轮 折板',
'窗光 墙角 日影 沙丘 屏风','磁场 星轨 扫描 粒子雨 光纤','方格 等高线 坐标 极坐标 点阵',
'同心 圆角块 射线 波普 条码','缎带 旋涡 波峰 云母 丝线','水下 水光 泡沫 水面 叶影']
LAYOUTS='hero duet stack ribbon gallery ledger split radial shelf cascade mosaic column perspective orbit steps dock strip focus fold panorama'.split()
MOVES='still push pull track crane arc rack'.split()
MATERIALS='matte satin chrome frost glass prism ceramic enamel grain steel'.split()
FORMS='object gesture wave board terminal transform trace code type sequence reply channels compare result capture'.split()
# family, pulse, tonal centre, harmony (scale degrees), melody in sixteenths, percussion, lead, harmony instrument
FAMILIES=['极简电子','明亮流行','切分律动','电影弦乐','原声轻快','数字碎拍','新古典','氛围空间','打击乐']
SCORES={}
_SHEET="""
Pivot 114 50 1645 1..5..3.2..6.5.. 048c bells air
Fader 102 45 6314 ..5..3.2..1...73 06ac ep sine
Notch 126 53 4516 3.5.8..7..3.5.2. 048ce mute keys
Trace 96 48 2516 2...6.5...3.1.2. 07ac pluck harp
Breeze 128 55 1564 3..3.565..8.7.5. 0468c pop piano
Citrus 118 50 4165 .6.8..5.3..2..51 048bc trumpet ep
Leap 136 48 6415 8.7.5..3..5.6.3. 038ac saw pizz
Daytrip 108 53 1451 5..6.5.3..1.2..3 048cf flute keys
Swerve 104 51 2516 .2.4..6..8.6.4.. 036af clav ep
Pogo 112 46 4615 6..1..3.5.6..8.. 069bc trumpet clav
Shuffle 93 53 1625 ..1.3..5.3..6.5. 057a keys mute
Strut 121 48 6152 .5..7.8..3..2.1. 0368be pizz brass
Vault 88 50 6435 6.....8...7.5... 08 strings piano
Summit 132 51 4156 1..3..5.8...7... 068e horn strings
Parade 116 46 6451 6.6..8..5..3..1. 0378c cello brass
Vista 78 55 1563 3.....2.5.....8. 0 flute strings
Birch 98 48 1425 1..2.3.5..3..2.. 06a marimba harp
Meadow 107 53 1642 5..8..7..6.3.2.. 038a harp pizz
Picnic 123 50 4511 .4.5.6..2.3..1.. 068c pizz marimba
Daisy 90 55 3625 3.2..1..6...5.2. 08b keys flute
Bitrate 150 47 6243 6.8.76.3.5.32.1. 03589d glitch saw
Switch 140 48 6154 .3..6.13..8.765. 039af square mute
Fold 158 52 3645 5..3.51...6.27.8 0368bd pluck cello
Offset 134 46 2514 2.4..7.5..16..32 047acf fm ep
Etude 72 53 1453 1...3.5.8.7.5... 0 piano strings
Waltz 100 48 1645 3...5..6.8.. 0 harp piano
Ivory 86 50 6251 6...5.4...2.1... 08 keys cello
Bloom 112 51 4162 4.6.8.6.5..3..2. 0 pizz keys
Dawn 66 48 1465 1.......5...3... 0 bells air
Reef 84 53 6254 6...8.....5...2. 08 flute sine
Nocturne 74 47 3626 3...7.6...2..... 0 glass strings
Cloud 96 55 1542 ..5...2...6.8... 0 ep harp
Meter 122 48 1564 1..5..8...5..3.. 03689e xylo pizz
Blocks 110 45 6415 6..6..3.1..3..5. 0358ac bongo marimba
Relay 145 50 5124 5.8..5..1.2..4.6 0368be cello horn
Spark 128 53 4215 4..6.8..2..5.3.1 0258ad marimba clav
"""
for i,row in enumerate(_SHEET.strip().splitlines()):
    key,bpm,tonic,chords,notes,kick,lead,comp=row.split()
    SCORES[key]=dict(family=i//4,bpm=int(bpm),tonic=int(tonic),chords=chords,notes=notes,kick=kick,lead=lead,comp=comp)
LEGACY={'flare':120,'prism':144,'drive':132,'velvet':96,'orbit':108,'pulse':120,'keys':84}
BPM={**LEGACY,**{k:v['bpm'] for k,v in SCORES.items()}}
def catalog():
    return {'palettes':{k:v.split()[-1] for k,v in THEMES.items()},
        'scores':{k:f"{FAMILIES[v['family']]} · {v['lead']} + {v['comp']} · {v['bpm']}" for k,v in SCORES.items()},
        'visual':FORMS,'layouts':LAYOUTS,'motion':MOVES,'materials':MATERIALS}

