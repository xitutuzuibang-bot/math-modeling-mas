import unittest, math
from tools.palette_contract import interpolate_rgb, build_palette, check_figure_palette
A=['#000000','#3F0A66','#7F1E6C','#B33359','#DB503B','#F47819','#FCA80D','#F6D847','#F9FCA0']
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
    def test_missing_not_zero(self): self.assertFalse(check_figure_palette(fig(missing_encoding='zero'),{})['passed'])
    def test_comparison_limits_differ(self): self.assertFalse(check_figure_palette({'figures':[fig(comparison_group='a'),fig(comparison_group='a',vmax=2)]},{})['passed'])
    def test_signed_without_center_or_absolute_label(self): self.assertFalse(check_figure_palette(fig(vmin=-1),{})['passed'])
    def test_light_categorical_line_requires_alternative(self): self.assertFalse(check_figure_palette(fig(encoding_kind='categorical',line_colors=['#F9FCA0'],redundant_encoding=[]),{})['passed'])
if __name__=='__main__': unittest.main()
