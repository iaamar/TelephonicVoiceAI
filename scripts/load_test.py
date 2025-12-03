#!/usr/bin/env python3
"""
Load testing script for CozmoAI voice agent system.
Simulates multiple concurrent calls to test scalability.
"""

import asyncio
import aiohttp
import time
import statistics
from typing import List, Dict
from datetime import datetime


class LoadTester:
    """
    Simulates concurrent calls to test system performance.
    """
    
    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        num_calls: int = 100,
        ramp_up_seconds: int = 10
    ):
        """
        Initialize load tester.
        
        Args:
            base_url: Base URL of the API
            num_calls: Number of concurrent calls to simulate
            ramp_up_seconds: Time to ramp up to full load
        """
        self.base_url = base_url
        self.num_calls = num_calls
        self.ramp_up_seconds = ramp_up_seconds
        
        self.results: List[Dict] = []
        self.errors: List[Dict] = []
    
    async def simulate_call(self, call_number: int) -> Dict:
        """
        Simulate a single call.
        
        Args:
            call_number: Call identifier
        
        Returns:
            Call result dictionary
        """
        call_id = f"LOAD_TEST_{call_number}"
        start_time = time.time()
        
        result = {
            "call_id": call_id,
            "call_number": call_number,
            "start_time": start_time,
            "success": False,
            "duration": 0,
            "error": None
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                # Simulate call creation
                async with session.post(
                    f"{self.base_url}/api/v1/telephony/incoming",
                    data={
                        "CallSid": call_id,
                        "From": f"+1555{call_number:07d}",
                        "To": "+15559999999",
                        "CallStatus": "ringing"
                    },
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 200:
                        result["success"] = True
                    else:
                        result["error"] = f"HTTP {response.status}"
        
        except asyncio.TimeoutError:
            result["error"] = "Timeout"
        
        except Exception as e:
            result["error"] = str(e)
        
        result["duration"] = time.time() - start_time
        
        return result
    
    async def run_load_test(self) -> Dict:
        """
        Run the load test.
        
        Returns:
            Test results dictionary
        """
        print(f"\n🚀 Starting Load Test")
        print(f"   Concurrent Calls: {self.num_calls}")
        print(f"   Ramp-up Time: {self.ramp_up_seconds}s")
        print(f"   Target: {self.base_url}")
        print("="*60)
        
        test_start = time.time()
        
        # Create tasks with ramp-up
        tasks = []
        delay_between_calls = self.ramp_up_seconds / self.num_calls
        
        for i in range(self.num_calls):
            # Add delay for ramp-up
            if i > 0:
                await asyncio.sleep(delay_between_calls)
            
            task = asyncio.create_task(self.simulate_call(i + 1))
            tasks.append(task)
            
            if (i + 1) % 10 == 0:
                print(f"   Started {i + 1}/{self.num_calls} calls...")
        
        print(f"\n⏳ Waiting for all calls to complete...")
        
        # Wait for all tasks to complete
        self.results = await asyncio.gather(*tasks)
        
        test_end = time.time()
        test_duration = test_end - test_start
        
        # Analyze results
        analysis = self._analyze_results(test_duration)
        
        # Print results
        self._print_results(analysis)
        
        return analysis
    
    def _analyze_results(self, test_duration: float) -> Dict:
        """Analyze test results."""
        successful = [r for r in self.results if r["success"]]
        failed = [r for r in self.results if not r["success"]]
        
        durations = [r["duration"] for r in successful]
        
        analysis = {
            "total_calls": len(self.results),
            "successful_calls": len(successful),
            "failed_calls": len(failed),
            "success_rate": len(successful) / len(self.results) * 100 if self.results else 0,
            "test_duration_seconds": test_duration,
            "calls_per_second": len(self.results) / test_duration if test_duration > 0 else 0
        }
        
        if durations:
            analysis.update({
                "avg_duration": statistics.mean(durations),
                "median_duration": statistics.median(durations),
                "min_duration": min(durations),
                "max_duration": max(durations),
                "p95_duration": self._percentile(durations, 95),
                "p99_duration": self._percentile(durations, 99)
            })
        
        # Error breakdown
        if failed:
            error_types = {}
            for r in failed:
                error = r.get("error", "Unknown")
                error_types[error] = error_types.get(error, 0) + 1
            analysis["error_breakdown"] = error_types
        
        return analysis
    
    def _percentile(self, data: List[float], p: int) -> float:
        """Calculate percentile."""
        sorted_data = sorted(data)
        k = (len(sorted_data) - 1) * p / 100
        f = int(k)
        c = f + 1
        if c >= len(sorted_data):
            return sorted_data[-1]
        return sorted_data[f] + (k - f) * (sorted_data[c] - sorted_data[f])
    
    def _print_results(self, analysis: Dict) -> None:
        """Print test results."""
        print("\n" + "="*60)
        print("📊 Load Test Results")
        print("="*60)
        
        print(f"\n📞 Call Statistics:")
        print(f"   Total Calls: {analysis['total_calls']}")
        print(f"   Successful: {analysis['successful_calls']}")
        print(f"   Failed: {analysis['failed_calls']}")
        print(f"   Success Rate: {analysis['success_rate']:.1f}%")
        
        print(f"\n⏱️  Performance:")
        print(f"   Test Duration: {analysis['test_duration_seconds']:.2f}s")
        print(f"   Calls/Second: {analysis['calls_per_second']:.2f}")
        
        if "avg_duration" in analysis:
            print(f"\n📈 Response Time:")
            print(f"   Average: {analysis['avg_duration']*1000:.0f}ms")
            print(f"   Median: {analysis['median_duration']*1000:.0f}ms")
            print(f"   Min: {analysis['min_duration']*1000:.0f}ms")
            print(f"   Max: {analysis['max_duration']*1000:.0f}ms")
            print(f"   p95: {analysis['p95_duration']*1000:.0f}ms")
            print(f"   p99: {analysis['p99_duration']*1000:.0f}ms")
        
        if "error_breakdown" in analysis:
            print(f"\n❌ Error Breakdown:")
            for error, count in analysis["error_breakdown"].items():
                print(f"   {error}: {count}")
        
        # Pass/Fail criteria
        print(f"\n{'='*60}")
        if analysis['success_rate'] >= 95:
            print("✅ PASS: Success rate >= 95%")
        else:
            print(f"❌ FAIL: Success rate {analysis['success_rate']:.1f}% < 95%")
        
        if analysis.get('p95_duration', 999) <= 1.0:
            print("✅ PASS: p95 latency <= 1s")
        else:
            print(f"⚠️  WARN: p95 latency {analysis.get('p95_duration', 0)*1000:.0f}ms")
        
        print("="*60)


async def main():
    """Main load test function."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Load test CozmoAI system')
    parser.add_argument('--calls', type=int, default=100, help='Number of concurrent calls')
    parser.add_argument('--ramp-up', type=int, default=10, help='Ramp-up time in seconds')
    parser.add_argument('--url', type=str, default='http://localhost:8000', help='Base URL')
    
    args = parser.parse_args()
    
    tester = LoadTester(
        base_url=args.url,
        num_calls=args.calls,
        ramp_up_seconds=args.ramp_up
    )
    
    await tester.run_load_test()


if __name__ == "__main__":
    asyncio.run(main())

