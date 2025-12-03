DEMO: 

1. https://www.loom.com/share/d7be49da8e32456891c54fc13b00dff4


2. Scaling & Latency 1-Pager

What Would Break at 1,000 Calls?
	1.	In-memory call state
Single-process memory usage grows too large (~6.6GB for 1,000 calls). Risk of crashes and garbage-collection thrashing around a few hundred calls.
	2.	Single event loop / single process
One FastAPI/Uvicorn process becomes congested around 150–300 calls. Call setup and media control begin to lag or timeout.
	3.	ChromaDB on local disk
File-based vector DB hits file-lock contention around 50+ queries per second. Knowledge-base lookups slow down and become unpredictable.
	4.	External API rate limits
OpenAI, ElevenLabs, and STT services will return 429 errors during burst traffic unless API keys, quotas, and throttling are managed.



How to Fix It

Phase 1: 100 → 300 calls
	•	Move session state out of process into a Redis cluster.
	•	Run multiple app workers (around 3) behind a load balancer.
	•	Keep ChromaDB but tune caching and reduce unnecessary knowledge-base calls.

Phase 2: 300 → 1,000 calls
	•	Scale to around 10 workers (horizontal scaling).
	•	Move vector search from ChromaDB to Pinecone or another managed vector DB.
	•	Self-host LiveKit with proper sizing for SFU nodes, TURN servers, and autoscaling.
	•	Implement API key sharding/rotation and throttling for LLM/STT/TTS calls.

Phase 3: 1,000 → 10,000 calls
	•	Move the entire system to Kubernetes.
	•	Use Horizontal Pod Autoscaling for both app and LiveKit.
	•	Deploy multi-region and use global load balancing.
	•	Centralize Redis, vector DB, and observability.


Where is the Latency Bottleneck Today?
	1.	TTS generation (~600ms)
This is currently the largest contributor. Can be improved by streaming small audio chunks and caching common responses.
	2.	LLM response (~700ms)
Time to first token plus generation time. Improve by shortening prompts, tightening system messages, caching repeated KB responses, and using faster models.
	3.	Knowledge base search (~500ms)
Vector lookup plus re-ranking. Improve by switching to Pinecone or another low-latency store and caching frequent queries.

With parallelization, streaming, and aggressive caching, total round-trip latency can be brought down to around 550ms, meeting the target of staying under 600ms.
