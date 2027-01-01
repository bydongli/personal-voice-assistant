# 003 · Opt-in network providers

Accepted. The v1 feed collector, validated [structured output](https://developers.openai.com/api/docs/guides/structured-outputs), optional web search and Realtime bootstrap are isolated from the UI and persistence code. English, Japanese and Chinese editions use one shared event grouping. Mocks use hand-authored equivalents. Neither translation quality nor semantic clustering quality can be established with mocks.

The default source list favors documented reuse conditions over breadth. Only exact HTTPS endpoints are accepted and redirects fail closed. Structured responses identify existing article indices. Data from publishers and tools is untrusted. Search answers are labeled separately and never mutate an edition. The server reserves a configured USD estimate per operation because actual speech-token counts are unknown before the session. These are planning estimates. Apply provider-side billing controls too.
