export const REPO = "https://github.com/ChrisLee1901/llm-release-guard";
export const ATTRIBUTION = `${REPO}/blob/main/data/ATTRIBUTION.md`;

const MASSIVE = {
  lang: "vi",
  name: "MASSIVE 1.1 (vi-VN)",
  url: "https://github.com/alexa/massive",
  licence: "CC BY 4.0",
  licenceUrl: "https://creativecommons.org/licenses/by/4.0/",
};

/** Contract name -> where its rows come from. The full notes are in data/ATTRIBUTION.md. */
export const SOURCES: Record<string, typeof MASSIVE & { withheld?: boolean }> = {
  "massive-json": MASSIVE,
  "massive-intent": MASSIVE,
  "qa-short": {
    lang: "vi",
    name: "XQuAD (vi)",
    url: "https://github.com/google-deepmind/xquad",
    licence: "CC BY-SA 4.0",
    licenceUrl: "https://creativecommons.org/licenses/by-sa/4.0/",
  },
  "tool-call": {
    lang: "en",
    name: "BFCL v3 simple",
    url: "https://github.com/ShishirPatil/gorilla",
    licence: "Apache 2.0",
    licenceUrl: "https://www.apache.org/licenses/LICENSE-2.0",
  },
  "summary-free": {
    lang: "vi",
    name: "WikiLingua (vi)",
    url: "https://github.com/esdurmus/Wikilingua",
    licence: "CC BY-NC-SA 3.0",
    licenceUrl: "https://creativecommons.org/licenses/by-nc-sa/3.0/",
    withheld: true,
  },
};
