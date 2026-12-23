import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageFilter


class RegistrationCLITest(unittest.TestCase):
    def test_registration_cli_json_exit_codes_and_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pixels = np.random.default_rng(42).integers(0, 256, (257, 321, 3), dtype=np.uint8)
            reference = Image.fromarray(pixels).filter(ImageFilter.GaussianBlur(2))
            target = root / 'target.png'
            reference.save(target)
            candidate = root / 'candidate.png'
            shifted = Image.new('RGB', reference.size, 'white')
            shifted.paste(reference, (-7, 5))
            shifted.save(candidate)
            out = root / 'report'
            command = [sys.executable, '-m', 'mass_blink', 'register', str(target), str(candidate),
                       '--out', str(out), '--json']
            accepted = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            report = json.loads(accepted.stdout)
            self.assertEqual(report['offset'], {'dx': 7, 'dy': -5})
            self.assertEqual(report, json.loads((out / 'registration.json').read_text()))
            transform = out / report['artifacts']['report']
            applied = subprocess.run(command + ['--apply-transform', str(transform)],
                                     capture_output=True, text=True, check=False)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(json.loads(applied.stdout)['status'], 'applied')
            invalid = subprocess.run(command + ['--apply-transform', str(transform), '--max-shift', '12'],
                                     capture_output=True, text=True, check=False)
            self.assertEqual(invalid.returncode, 2, invalid.stderr)
            self.assertEqual(json.loads(invalid.stdout)['status'], 'error')
            blank = root / 'blank.png'
            Image.new('RGB', reference.size, 'gray').save(blank)
            uncertain = subprocess.run([sys.executable, '-m', 'mass_blink', 'register', str(blank), str(blank),
                                        '--out', str(out), '--json'], capture_output=True, text=True, check=False)
            self.assertEqual(uncertain.returncode, 1, uncertain.stderr)
            self.assertEqual(json.loads(uncertain.stdout)['status'], 'uncertain')


if __name__ == '__main__':
    unittest.main()
