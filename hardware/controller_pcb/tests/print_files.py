"""Exercise comparisons between real print meshes and the fitted STEP files."""

from pathlib import Path
import sys
import unittest

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from check_exports import check_print_shape, check_surface, read

ROOT = Path(__file__).resolve().parents[1]


class PrintFiles(unittest.TestCase):
    def test_mirrored_lid(self):
        step = read(ROOT / "case/case_lid.step")
        lid = trimesh.load_mesh(ROOT / "case/case_lid.stl")
        check_print_shape("lid", lid, step)
        mirror = trimesh.transformations.reflection_matrix(lid.bounds.mean(axis=0), [1, 0, 0])
        wrong = lid.copy().apply_transform(mirror)
        self.assertTrue(wrong.is_volume)
        self.assertAlmostEqual(wrong.volume, lid.volume)
        np.testing.assert_allclose(wrong.bounds, lid.bounds, atol=1e-6)
        with self.assertRaisesRegex(ValueError, "surfaces differ"):
            check_print_shape("mirror", wrong, step)

    def test_coloured_label(self):
        step = read(ROOT / "case/fan_cable_tag.step")
        tag = trimesh.load_mesh(ROOT / "case/fan_cable_tag.stl")
        self.assertGreater(len(step.Solids()), 1)
        check_print_shape("label", tag, step)
        with self.assertRaisesRegex(ValueError, "surfaces differ"):
            check_print_shape("shift", tag.apply_translation([0.05, 0, 0]), step)

    def test_missing_feature_between_vertices(self):
        # The four vertices of this tetrahedron are also box corners.
        full = trimesh.creation.box()
        cut = trimesh.Trimesh(
            vertices=0.5 * np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]]),
            faces=[[0, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]],
        )
        self.assertTrue(cut.is_volume)
        self.assertTrue(all(any(np.array_equal(p, q) for q in full.vertices) for p in cut.vertices))
        with self.assertRaisesRegex(ValueError, "surfaces differ"):
            check_surface("new face", cut, full)
        with self.assertRaisesRegex(ValueError, "surfaces differ"):
            check_surface("missing corners", full, cut)


if __name__ == "__main__":
    unittest.main()
