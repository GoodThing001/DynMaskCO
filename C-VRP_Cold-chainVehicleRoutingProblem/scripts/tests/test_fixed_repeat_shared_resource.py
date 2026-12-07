"""Shared GPU admission checks use only mocked resource counters."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
from start_fixed_repeat_shared import choose


class SharedResource(unittest.TestCase):
    def resources(self):
        return dict(available_memory_GB=32,disk_free_GB=100,affinity=[2,3],cpu_percent=[0,0,5,80],
            gpu_summary='0, NVIDIA GeForce RTX 5090, GPU-mock0, 32607, 6000, 100\n1, NVIDIA GeForce RTX 5090, GPU-mock1, 32607, 3500, 90',
            compute_apps='GPU-mock0, 100, 24000')

    def test_busy_gpu_with_memory_is_allowed(self):
        gpu,cpu=choose(self.resources());self.assertEqual(gpu[2],'GPU-mock0');self.assertEqual(cpu,2)

    def test_free_memory_required_even_with_low_utilization(self):
        r=self.resources();r['gpu_summary']='0, NVIDIA GeForce RTX 5090, GPU-mock0, 32607, 5000, 0'
        self.assertIsNone(choose(r))

    def test_cpu_and_disk_still_required(self):
        r=self.resources();r['cpu_percent']=[0,0,90,80];self.assertIsNone(choose(r))
        r=self.resources();r['disk_free_GB']=14;self.assertIsNone(choose(r))

    def test_most_free_memory_selected(self):
        r=self.resources();r['gpu_summary']='0, NVIDIA GeForce RTX 5090, GPU-mock0, 32607, 6000, 100\n1, NVIDIA GeForce RTX 5090, GPU-mock1, 32607, 7000, 100'
        self.assertEqual(choose(r)[0][2],'GPU-mock1')


if __name__=='__main__':unittest.main()
