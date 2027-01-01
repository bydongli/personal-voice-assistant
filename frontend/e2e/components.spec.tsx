import { test, expect } from "@playwright/test";
import { renderToStaticMarkup } from "react-dom/server";
import { Sources, Waveform } from "../src/components";
import React from "react";

test("source component escapes untrusted titles and excludes unsafe links", () => {
  const html = renderToStaticMarkup(
    <Sources
      items={[
        { name: "<script>bad</script>", url: "javascript:alert(1)" },
        {
          name: "Desk",
          url: "https://example.org",
          published: "2026-12-31T00:00:00Z",
        },
      ]}
    />,
  );
  expect(html).toContain("&lt;script&gt;");
  expect(html).not.toContain("javascript:");
  expect(html).toContain('rel="noreferrer"');
  expect(html).toContain("2026-12-31");
});
test("waveform is decorative", () => {
  expect(renderToStaticMarkup(<Waveform />)).toContain('aria-hidden="true"');
});
