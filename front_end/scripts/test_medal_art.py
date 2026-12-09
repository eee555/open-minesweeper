"""资源预算回归：从仓库根目录运行 python -m unittest discover -s front_end/scripts -p test_medal_art.py。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageChops, ImageStat

from build_medal_art import prepare


EXPECTED = {
    'breakthrough.webp', 'breakthrough-nf.webp', 'speed.webp', 'speed-nf.webp', 'mastery.webp', 'mastery-nf.webp',
    'precision.webp', 'precision-nf.webp', 'precision-three.webp', 'precision-nf-three.webp',
    'registered.webp', 'reviewed.webp', 'levels.webp', 'levels-nf.webp', 'modes.webp', 'saolei.webp', 'shareholder.webp',
    'weekly-speed-2026-total.webp', 'weekly-speed-2026-best.webp',
}


class MedalTemplateAlphaTests(unittest.TestCase):
    def test_prepare_preserves_dark_grey_and_semitransparent_subject_pixels(self):
        colors = [(0, 0, 0, 255), (170, 170, 170, 255), (240, 200, 100, 128)]
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'subject.png'
            source = Image.new('RGBA', (3, 1))
            source.putdata(colors)
            source.save(path)
            result = prepare(path)
        self.assertEqual([result.getpixel((x, 159)) for x in range(158, 161)], colors)
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0, 0))

    def test_prepare_rejects_opaque_and_empty_templates(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'invalid.png'
            for source in [Image.new('RGB', (8, 8), 'black'), Image.new('RGBA', (8, 8), (0, 0, 0, 255)), Image.new('RGBA', (8, 8), (0, 0, 0, 0))]:
                with self.subTest(mode=source.mode, pixel=source.getpixel((0, 0))):
                    source.save(path)
                    with self.assertRaises(ValueError):
                        prepare(path)


class MedalArtBudgetTests(unittest.TestCase):
    def test_shipped_images_fit_the_low_bandwidth_budget(self):
        root = Path(__file__).resolve().parents[1] / 'public' / 'assets' / 'medals'
        files = [path for path in root.rglob('*') if path.is_file()]
        names = set()
        largest = 0
        for path in files:
            rel = path.relative_to(root)
            size = path.stat().st_size
            largest = max(largest, size)
            with self.subTest(image=str(rel)):
                overlay = rel.parts[0] == 'difficulty'
                self.assertEqual(len(rel.parts), 2 if overlay else 1)
                self.assertLessEqual(size, 2048 if overlay else 8 * 1024)
                with Image.open(path) as image:
                    self.assertEqual(image.format, 'WEBP')
                    self.assertEqual(image.size, (64, 64) if overlay else (128, 128))
                    self.assertIn('A', image.getbands())
                    image.load()
            names.add(rel.as_posix())
        self.assertEqual(names, EXPECTED | {'difficulty/b.webp', 'difficulty/i.webp', 'difficulty/e.webp'})
        self.assertLessEqual(6 * largest, 44 * 1024)


class MedalMarkTests(unittest.TestCase):
    assets = Path(__file__).resolve().parents[1] / 'public' / 'assets'
    marks = assets / 'medal-marks'

    def test_2026_awards_keep_the_two_horse_profiles(self):
        # Ear tip, muzzle, and the transparent gap under the face on each approved 128px mark.
        profiles = {
            'total': ((45, 7), (20, 51), (44, 52)),
            'best': ((84, 12), (122, 60), (116, 84)),
        }
        for award, (ear, muzzle, gap) in profiles.items():
            with self.subTest(award=award), Image.open(self.marks / f'weekly-speed-2026-{award}.webp') as image:
                alpha = image.getchannel('A')
                self.assertGreater(alpha.getpixel(ear), 192)
                self.assertGreater(alpha.getpixel(muzzle), 192)
                self.assertLess(alpha.getpixel(gap), 64)

    def test_marks_match_the_shipped_series_and_bandwidth_budget(self):
        files = [path for path in self.marks.rglob('*') if path.is_file()]
        self.assertEqual({path.relative_to(self.marks).as_posix() for path in files}, EXPECTED)
        sizes = [path.stat().st_size for path in files]
        self.assertLessEqual(max(sizes), 8 * 1024)
        self.assertLessEqual(6 * max(sizes), 44 * 1024)
        previous_bytes = sum(path.stat().st_size for path in (self.assets / 'medals').rglob('*.webp'))
        self.assertLessEqual(previous_bytes + sum(sizes), 160 * 1024)

    def test_mask_and_full_color_marks(self):
        for name in sorted(EXPECTED):
            with self.subTest(image=name), Image.open(self.marks / name) as image:
                self.assertEqual(image.format, 'WEBP')
                self.assertEqual(image.size, (128, 128))
                self.assertIn('A', image.getbands())
                alpha = image.getchannel('A')
                self.assertEqual(alpha.getextrema(), (0, 255))
                visible = ImageStat.Stat(image.convert('RGB'), mask=alpha).extrema
                if name == 'saolei.webp':
                    # Two visible identities require both tonal variation and actual color.
                    self.assertTrue(any(low < high for low, high in visible))
                    chroma = ImageChops.difference(image.getchannel('B'), image.getchannel('R'))
                    self.assertGreater(ImageStat.Stat(chroma, mask=alpha).extrema[0][1], 0)
                else:
                    self.assertEqual(visible, [(255, 255)] * 3)

    def test_flagless_variants_have_an_opaque_disc_with_a_central_cutout(self):
        for name in sorted(name for name in EXPECTED if '-nf' in name):
            with self.subTest(image=name), Image.open(self.marks / name) as nf, Image.open(self.marks / name.replace('-nf', '')) as plain:
                disc = nf.getchannel('A')
                for point in [(64, 6), (64, 121), (6, 64), (121, 64)]:
                    self.assertGreater(disc.getpixel(point), 192)
                for point in [(8, 8), (119, 8), (8, 119), (119, 119)]:
                    self.assertEqual(disc.getpixel(point), 0)
                self.assertEqual(disc.crop((32, 32, 96, 96)).getextrema(), (0, 255))
                self.assertGreater(sum(disc.histogram()[128:]), sum(plain.getchannel('A').histogram()[128:]))


if __name__ == '__main__':
    unittest.main()
