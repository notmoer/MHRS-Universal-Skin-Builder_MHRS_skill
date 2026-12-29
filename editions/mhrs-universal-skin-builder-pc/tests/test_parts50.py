import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import parts50


def row(index, name, target, *, en="", weighted=1, anchor=False, match="unmatched"):
    return dict(index=index, name=name, en_name=en, target=target,
                weighted_vertices=weighted, anchor=anchor, match=match)


class Parts50(unittest.TestCase):
    def test_synthetic_combinations(self):
        sample=[row(0,'Back Hair.1','Head_00'),row(1,'qz_0_0','Waist_00'),row(2,'Breast_L','Spine_01')]
        for indices in ((0,1,2),(0,1),(0,2),(0,)):
            self.assertEqual(parts50.classify([sample[i] for i in indices]),
                             {i:('hair','skirt','breast')[i] for i in indices})

    def test_hf_alias_is_hair_from_source_family(self):
        rows = [row(7 + i, f"hf_{i // 8}_{i % 8}", "Head_00", en="Skirt_0_0")
                for i in range(45)]
        got = parts50.classify(rows)
        self.assertEqual(len(got), 45)
        self.assertEqual(set(got.values()), {"hair"})

    def test_target_weight_anchor_and_human_gates(self):
        rows = [
            row(0, "Back Hair.1", "Head_00"),
            row(1, "Back Hair.2", "Head_00", anchor=True),
            row(2, "Back Hair.3", "Head_00", weighted=0),
            row(3, "Back Hair.4", "Waist_00"),
            row(4, "Eye_L", "Head_00"),
            row(5, "操作中心 hair", "Head_00", match="control"),
            row(6, "hair accessory ribbon", "Head_00"),
            row(7, "Skirt_0_0", "Spine_01"),
            row(8, "Breast_L", "Spine_01"),
            row(9, "Breast jewelry", "Spine_01"),
        ]
        self.assertEqual(parts50.classify(rows), {0: "hair", 8: "breast"})

    def test_no_alias_only_and_ambiguous_labels(self):
        rows = [
            row(2, "opaque_12_0", "Head_00", en="Hair_12_0"),
            row(3, "hair skirt", "Head_00"),
            row(4, "qz_2_4", "Spine_01", en="Skirt_2_4"),
        ]
        self.assertEqual(parts50.classify(rows), {})

    def test_hair_breast_source_vocabulary(self):
        rows = [
            row(10, "cefa_a1", "Head_00"),
            row(11, "suifa B2", "Head_00"),
            row(12, "houfa__root", "Head_00"),
            row(13, "中文前发02", "Head_00"),
            row(14, "bust_L_01", "Spine_01"),
            row(15, "Skirt_0_0", "Head_00"),
        ]
        self.assertEqual(parts50.classify(rows), {
            10: "hair", 11: "hair", 12: "hair", 13: "hair", 14: "breast"
        })

    def test_head_skirt_alias_and_qz_source_pattern(self):
        rows = [
            row(143, "hf_0_0", "Head_00", en="Skirt_0_0"),
            row(300, "qz_0_0", "Waist_00", en="Skirt_0_0"),
            row(301, "qz_0_1", "Waist_00", en=""),
        ]
        self.assertEqual(parts50.classify(rows), {
            143: "hair", 300: "skirt", 301: "skirt"
        })


if __name__ == "__main__":
    unittest.main(verbosity=2)
