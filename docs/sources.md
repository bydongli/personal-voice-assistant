# Source review

Feed metadata and parseability were checked on 1 January 2027. Only the opt-in live collector contacts these publishers. Subscription access alone does not grant redistribution rights. Recheck terms, attribution and exclusions before changing use or distributing an app.

| Input | Basis and limits |
| --- | --- |
| [Financial Services Agency of Japan](https://www.fsa.go.jp/kouhou/rss.html) | Japanese RSS 2.0. The [website rules](https://www.fsa.go.jp/rules/index.html) refer to PDL 1.0, subject to exceptions. Daywave links and credits the source. Translations and analysis are adaptations. |
| [Federal Reserve Board](https://www.federalreserve.gov/feeds/feeds.htm) | English press release RSS 2.0. The [Board notice](https://www.federalreserve.gov/disclaimer.htm) identifies public-domain material and exclusions. No seals, photos or third-party attachments are collected. |
| [Kubernetes blog](https://kubernetes.io/blog/) | Chinese, English and Japanese RSS 2.0 feeds. The [website repository](https://github.com/kubernetes/website) uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Translated entries count as the same publisher. The UI credits the source, links to the original, labels adaptations and includes an author when supplied. |

These are starter sources. They can yield sparse or empty days and do not cover the full payments or AI market. No private publications, scraped pages, third-party image downloads or access workarounds are included. The shortlisted Taiwanese financial regulator feed returned HTTP 403 and was excluded.

To add a permitted feed, copy config/news.json under data, set NEWS_CONFIG and supply a unique name, lang (en, zh, ja), quality from 0 to 1, and an exact public HTTPS RSS or Atom URL. Set publisher to group localized editions. The administrator controls this file. Confirm the source permits excerpt processing and sending excerpts to your selected AI service. Subscription credentials and tokenized URLs are unsupported.

The reader requires explicit publication timestamps and HTTPS article links. It skips undated or update-only entries and ignores redirects. It reads at most 20 feeds and 100 entries per feed, with a 3 MB XML limit and 600-character excerpt cap. Stories are paraphrases of available evidence. Model analysis and source agreement do not establish factual correctness. Follow the links before relying on claims.
