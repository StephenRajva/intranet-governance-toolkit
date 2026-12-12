# Interview notes (for the author)

**Pitch:** "I built a governance toolkit for a SharePoint intranet: it finds stale and orphaned sites and drafts the decommission notices, checks document metadata against a term store and produces a bulk-fix list, finds duplicate content, measures the portal with page analytics and zero-result searches, tracks the request queue against SLAs, and generates SharePoint site scripts so new sites start with the right libraries and required metadata."

**Know cold**
- SharePoint basics: site collection, team vs communication site, document library vs list, columns/metadata, content types, term store (managed metadata), permissions and external sharing, hub sites.
- Site scripts and site designs (site templates): JSON actions such as createSPList, addSPField/addSPFieldXml, addNavLink; deployed with Add-SPOSiteScript / Add-SPOSiteDesign.
- Why metadata beats folders: filtering, views, search refiners, retention.
- Decommission process and why external sharing is checked first.
- Portal success measures: page views, unique visitors, trend, search success rate, zero-result searches.
- ServiceNow-style request handling: priority, SLA, peer QA.

**Be honest about:** the intranet is fictional and the scripts were generated and validated, not deployed to a real tenant.
