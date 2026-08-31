# Deduplication

1. GUID / RSS id  
2. Canonical URL (host, path; strip www and query)  
3. Normalized title hash (`content_hash`)  
4. Title token Jaccard ≥ 0.82  

Deterministic. No LLM. Syndicated copies should collapse before confirmation counting.
