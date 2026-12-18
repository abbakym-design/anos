import importlib.util
import pathlib
import unittest

spec=importlib.util.spec_from_file_location('memory_cap',pathlib.Path(__file__).resolve().parents[2]/'lab/acceptance-memory-cap.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class MemoryCapTest(unittest.TestCase):
    def test_pci_hole_does_not_count_as_ram(self):
        result=module.calculate('00000000-7fffffff : System RAM\n80000000-ffffffff : Reserved\n100000000-3ffffffff : System RAM')
        self.assertEqual(result['kernelArgument'],'mem=6291456K')
        self.assertEqual(result['mappedRAMBytesBeforeKernelReservations'],4*1024**3)

    def test_kernel_subranges_are_not_counted_twice(self):
        result=module.calculate('00000000-1ffffffff : System RAM\n  100000-ffffff : Kernel code')
        self.assertEqual(result['memoryCapKiB'],4194304)

    def test_hidden_and_overlapping_maps_are_rejected(self):
        for text in ['00000000-00000000 : System RAM','00000000-ffffffff : System RAM\n80000000-1ffffffff : System RAM']:
            with self.assertRaises(ValueError): module.calculate(text)
