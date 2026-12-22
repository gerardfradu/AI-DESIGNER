import unittest
import numpy as np
from linkgeo_designer.hard_preserve import restore


class HardPreserveTests(unittest.TestCase):
    def _case(self, height, width):
        rng = np.random.default_rng(20261219 + height + width)
        source = rng.integers(0, 256, (height, width, 4), dtype=np.uint8)
        source[:, :, 3] = 255
        generated = rng.integers(0, 256, (height, width, 4), dtype=np.uint8)
        generated[:, :, 3] = 255
        generated_before = generated.copy()
        protected = np.zeros((height, width), dtype=bool)
        protected[height // 5:height // 3, width // 7:width // 4] = True
        protected[height // 2:height * 3 // 4, width * 2 // 3:width * 5 // 6] = True
        protected[height // 3:height // 2, width // 2:width * 3 // 5] = True
        alpha = np.full((height, width), 255, dtype=np.uint8)
        alpha[:4, :] = 0
        return source, generated, generated_before, protected, alpha

    def test_exact_rgba_multiple_masks_2k(self):
        source, generated, generated_before, mask, alpha = self._case(1152, 2048)
        result, opacity = restore(source, generated, mask, alpha)
        self.assertTrue(np.array_equal(result[mask], source[mask]))
        self.assertTrue(np.array_equal(opacity[mask], source[:, :, 3][mask]))
        self.assertTrue(np.array_equal(generated, generated_before))
        self.assertTrue(np.all(opacity >= 0))
        self.assertTrue(np.all(opacity <= 255))

    def test_exact_rgba_multiple_masks_4k(self):
        source, generated, generated_before, mask, alpha = self._case(2160, 3840)
        result, opacity = restore(source, generated, mask, alpha)
        self.assertTrue(np.array_equal(result[mask], source[mask]))
        self.assertTrue(np.array_equal(opacity[mask], source[:, :, 3][mask]))

    def test_transition_does_not_change_protected_alpha(self):
        source, generated, generated_before, mask, alpha = self._case(128, 192)
        _result, opacity = restore(source, generated, mask, alpha)
        self.assertTrue(np.array_equal(opacity[mask], source[:, :, 3][mask]))
        self.assertTrue(np.any(opacity[~mask] < alpha[~mask]))

    def test_zero_radius(self):
        source, generated, generated_before, mask, alpha = self._case(40, 60)
        result, opacity = restore(source, generated, mask, alpha, radius=0)
        self.assertTrue(np.array_equal(result[mask], source[mask]))
        self.assertTrue(np.array_equal(opacity[~mask], alpha[~mask]))

    def test_rejects_mismatched_shapes(self):
        with self.assertRaises(ValueError):
            restore(np.zeros((10, 10, 4), np.uint8), np.zeros((9, 10, 4), np.uint8),
                    np.zeros((10, 10), bool), np.zeros((10, 10), np.uint8))


if __name__ == '__main__':
    unittest.main()
