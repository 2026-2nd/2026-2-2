"""데이터·특성·분할·평가 함수가 README 에 적은 대로인지 확인하는 테스트.

실행 (저장소 맨 위 폴더에서, 추가 설치 불필요)
    python -m unittest discover -s tests -v

확인하는 것
    1. 집계 파일: 건수 합이 원본 행 수 3,000,000 이고, 역 639개가 모두 좌표를 가짐
    2. 특성: 행 99,255 · 장소 544 · 특성 14개 결측 0
    3. 타깃 누수 방지: o_board_other / d_alight_other 에 자기 동선의 건수가 빠져 있음
    4. 동선 단위 분할: 세 세트에 같은 동선이 없고, 동선 수가 17,928 · 4,482 · 5,603
    5. 평가 함수: 완벽한 예측이면 MAE 0, R² 1
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))   # src/ 의 모듈을 불러오기 위해
from features import DATA, FEATURES, evaluate, load_dataset, split_by_route  # noqa: E402


class TestProcessedData(unittest.TestCase):
    def test_total_trips_equals_raw_rows(self):
        od = pd.read_csv(DATA / 'od_hour.csv')
        self.assertEqual(int(od['n'].sum()), 3_000_000)

    def test_daily_counts_cover_66_weekdays(self):
        daily = pd.read_csv(DATA / 'daily_counts.csv')
        self.assertEqual(len(daily), 66)
        self.assertEqual(int(daily['n'].sum()), 3_000_000)

    def test_all_stations_have_coordinates(self):
        st = pd.read_csv(DATA / 'stations_matched.csv')
        self.assertEqual(len(st), 639)
        self.assertEqual(int(st[['lat', 'lon']].isna().sum().sum()), 0)


class TestFeaturesAndSplit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df, cls.places, cls.P, cls.st = load_dataset()
        cls.sub, cls.val, cls.test, cls.sub_pairs, cls.val_pairs, cls.test_pairs = split_by_route(cls.df)

    def test_dataset_shape(self):
        self.assertEqual(len(self.df), 99_255)
        self.assertEqual(self.st['place'].nunique(), 544)
        self.assertEqual(len(FEATURES), 14)
        self.assertEqual(int(self.df[FEATURES].isna().sum().sum()), 0)

    def test_target_is_log1p_of_trips(self):
        np.testing.assert_allclose(np.expm1(self.df['y']), self.df['trips'])

    def test_station_volume_features_exclude_own_route(self):
        # 자기 동선 몫을 다시 더하면 출발역(도착역)의 같은 시각 전체 승차(하차)와 같아야 함
        board_total = self.df.groupby(['o', 'hour'])['trips'].transform('sum')
        alight_total = self.df.groupby(['d', 'hour'])['trips'].transform('sum')
        np.testing.assert_array_equal(self.df['o_board_other'] + self.df['trips'], board_total)
        np.testing.assert_array_equal(self.df['d_alight_other'] + self.df['trips'], alight_total)
        self.assertTrue((self.df['o_board_other'] >= 0).all())

    def test_no_route_in_two_sets(self):
        s, v, t = set(self.sub_pairs), set(self.val_pairs), set(self.test_pairs)
        self.assertEqual(len(s & v), 0)
        self.assertEqual(len(s & t), 0)
        self.assertEqual(len(v & t), 0)
        self.assertEqual(set(self.sub['pair']) & set(self.test['pair']), set())

    def test_split_sizes(self):
        self.assertEqual((len(self.sub_pairs), len(self.val_pairs), len(self.test_pairs)), (17_928, 4_482, 5_603))
        self.assertEqual(len(self.sub) + len(self.val) + len(self.test), len(self.df))

    def test_split_is_reproducible(self):
        again = split_by_route(self.df)
        self.assertEqual(list(again[5]), list(self.test_pairs))      # seed 42 → 같은 테스트 동선


class TestEvaluate(unittest.TestCase):
    def test_perfect_prediction(self):
        class Perfect:
            def predict(self, x):
                return x['y'].to_numpy()
        frame = pd.DataFrame({'y': np.log1p([0, 3, 10, 120])})
        m = evaluate(Perfect(), frame, frame['y'])
        self.assertAlmostEqual(m['MAE'], 0.0)
        self.assertAlmostEqual(m['RMSE'], 0.0)
        self.assertAlmostEqual(m['R2'], 1.0)
        self.assertAlmostEqual(m['R2_log'], 1.0)

    def test_negative_prediction_is_clipped_to_zero_trips(self):
        class Negative:
            def predict(self, x):
                return np.full(len(x), -2.0)
        frame = pd.DataFrame({'y': np.log1p([0, 0])})
        self.assertAlmostEqual(evaluate(Negative(), frame, frame['y'])['MAE'], 0.0)


if __name__ == '__main__':
    unittest.main()
