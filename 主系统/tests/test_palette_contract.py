import unittest, math, json
from pathlib import Path
from tools.palette_contract import interpolate_rgb, build_palette, check_figure_palette
A=['#000000','#3F0A66','#7F1E6C','#B33359','#DB503B','#F47819','#FCA80D','#F6D847','#F9FCA0']
PALETTE=json.loads((Path(__file__).resolve().parents[1]/'templates/figures/palettes.json').read_text(encoding='utf-8'))
def fig(**kw):
    d=dict(palette_id='user_ember_v1',norm='linear',vmin=0,vmax=1,center=None,missing_encoding='gray hatch',encoding_kind='sequential',quantity='value',units='1'); d.update(kw); return d
class PaletteTests(unittest.TestCase):
    def test_exact_anchor_values_at_i_over_8(self):
        for i,c in enumerate(A): self.assertEqual(interpolate_rgb(A,i/8),[int(c[j:j+2],16)/255 for j in (1,3,5)])
    def test_samples_at_j_over_255(self):
        for j,c in enumerate(build_palette(A)): self.assertEqual(c,interpolate_rgb(A,j/255))
    def test_endpoints_black_yellow(self): self.assertEqual([build_palette(A)[0],build_palette(A)[-1]],[[0,0,0],[249/255,252/255,160/255]])
    def test_256_finite_rgb(self): self.assertTrue(all(len(c)==3 and all(math.isfinite(v) and 0<=v<=1 for v in c) for c in build_palette(A)) and len(build_palette(A))==256)
    def test_ordered_luminance(self):
        def lum(c): return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for v,w in zip(c,(.2126,.7152,.0722)))
        ls=list(map(lum,build_palette(A))); self.assertTrue(all(x<=y for x,y in zip(ls,ls[1:])))
    def test_missing_not_zero(self): self.assertFalse(check_figure_palette(fig(missing_encoding='zero'),PALETTE)['passed'])
    def test_comparison_limits_differ(self): self.assertFalse(check_figure_palette({'figures':[fig(comparison_group='a'),fig(comparison_group='a',vmax=2)]},PALETTE)['passed'])
    def test_signed_without_center_or_absolute_label(self): self.assertFalse(check_figure_palette(fig(vmin=-1),PALETTE)['passed'])
    def test_light_categorical_line_requires_alternative(self): self.assertFalse(check_figure_palette(fig(encoding_kind='categorical',line_colors=['#F9FCA0'],redundant_encoding=[]),PALETTE)['passed'])
    def test_valid_mapping_and_historical_palette(self):
        self.assertTrue(check_figure_palette(fig(),PALETTE)['passed'])
        self.assertTrue(check_figure_palette(fig(palette_id='slate_sand'),PALETTE)['passed'])
    def test_unknown_palette_id_rejected(self):
        result=check_figure_palette(fig(palette_id='bogus'),PALETTE)
        self.assertFalse(result['passed']); self.assertTrue(any('palette_id' in e for e in result['errors']))
    def test_palette_id_must_match_encoding_kind(self):
        self.assertFalse(check_figure_palette(fig(palette_id='slate_clay'),PALETTE)['passed'])
    def test_unknown_normalization_rejected(self):
        result=check_figure_palette(fig(norm='bogus'),PALETTE)
        self.assertFalse(result['passed']); self.assertTrue(any('norm' in e for e in result['errors']))
    def test_zero_centered_diverging_requires_reproducible_mapping(self):
        signed=fig(palette_id='slate_clay',encoding_kind='diverging',norm='two_slope',vmin=-1,vmax=2,center=0)
        self.assertTrue(check_figure_palette(signed,PALETTE)['passed'])
        for changes in ({'norm':'linear'},{'center':None},{'center':2}):
            self.assertFalse(check_figure_palette(dict(signed,**changes),PALETTE)['passed'])
    def test_two_slope_requires_finite_interior_center(self):
        for center in (None, float('nan'), -1, 2):
            signed=fig(palette_id='slate_clay',encoding_kind='diverging',norm='two_slope',vmin=-1,vmax=2,center=center)
            self.assertFalse(check_figure_palette(signed,PALETTE)['passed'])
if __name__=='__main__': unittest.main()
