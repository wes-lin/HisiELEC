"""Compile the production Annex-B detector and check short/record boundaries."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AnnexBDetection(unittest.TestCase):
    def test_production_detector(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'test.cpp'
            src.write_text('''#include "AnnexB.h"
#include <cassert>
int main() {
  using HISIELEC::HasAnnexBStartCode;
  const uint8_t shortCode[]={0,0,1,0x40};
  const uint8_t longCode[]={0,0,0,1,0x67};
  const uint8_t avcc[]={1,100,0,31,255,225,0};
  const uint8_t hvcc[]={1,1,96,0,0,0};
  const uint8_t invalid[]={0,0,0,2,0x40};
  assert(!HasAnnexBStartCode(nullptr,99));
  for (unsigned n=0;n<3;++n) assert(!HasAnnexBStartCode(shortCode,n));
  assert(!HasAnnexBStartCode(longCode,3));
  assert(HasAnnexBStartCode(shortCode,sizeof(shortCode)));
  assert(HasAnnexBStartCode(longCode,sizeof(longCode)));
  assert(!HasAnnexBStartCode(avcc,sizeof(avcc)));
  assert(!HasAnnexBStartCode(hvcc,sizeof(hvcc)));
  assert(!HasAnnexBStartCode(invalid,sizeof(invalid)));
}
''')
            exe = Path(tmp) / 'test'
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-I', str(ROOT / 'overlay/kodi/xbmc/cores/VideoPlayer/HiSTB'),
                            str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_open_and_reset_both_guard_converter(self):
        source = (ROOT / 'overlay/kodi/xbmc/cores/VideoPlayer/HiSTB/VideoHiSTB.cpp').read_text()
        self.assertIn('!HasAnnexBStartCode(hints.extradata.GetData(),hints.extradata.GetSize())', source)
        self.assertIn('!HasAnnexBStartCode(m_hints.extradata.GetData(),m_hints.extradata.GetSize())', source)


if __name__ == '__main__':
    unittest.main()
