import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw


class LandmarksCLITest(unittest.TestCase):
    def test_landmark_cli_accept_uncertain_replay_and_input_error(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image = Image.new('RGB', (160, 120), 'white')
            ImageDraw.Draw(image).ellipse((25, 30, 78, 90), fill='navy')
            target = root / 'target.png'
            image.save(target)
            points = root / 'points.json'
            out = root / 'out'

            def save_points(locations):
                points.write_text(json.dumps({'schema_version': 1, 'points': [
                    {'candidate': xy, 'reference': xy} for xy in locations]}))

            save_points([[20, 20], [140, 20], [20, 100], [140, 100]])
            command = [sys.executable, '-m', 'mass_blink', 'landmarks', str(target), str(target),
                       '--out', str(out), '--json']
            accepted = subprocess.run(command + ['--points', str(points)], capture_output=True, text=True, check=False)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            report = json.loads(accepted.stdout)
            self.assertEqual(report['method'], 'landmark_similarity')
            self.assertEqual(report, json.loads((out / 'registration.json').read_text()))
            transform = out / report['artifacts']['report']
            applied = subprocess.run(command + ['--apply-transform', str(transform)],
                                     capture_output=True, text=True, check=False)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(json.loads(applied.stdout)['status'], 'applied')
            save_points([[20, 20], [21, 21], [20, 22]])
            uncertain = subprocess.run(command + ['--points', str(points)], capture_output=True, text=True, check=False)
            self.assertEqual(uncertain.returncode, 1, uncertain.stderr)
            self.assertEqual(json.loads(uncertain.stdout)['status'], 'uncertain')
            invalid = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(invalid.returncode, 2, invalid.stderr)
            self.assertEqual(json.loads(invalid.stdout)['status'], 'error')


if __name__ == '__main__':
    unittest.main()
