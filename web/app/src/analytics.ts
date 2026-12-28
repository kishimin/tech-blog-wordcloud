/** What the tag needs of the window: its document, its address and Google's queue. */
export interface MeasuredPage {
  readonly document: Document;
  readonly location: { readonly hostname: string };
  /** The commands for gtag.js, which looks for them under this name. */
  dataLayer?: IArguments[];
}

// Compared instead of a build setting: the browser tests use the very build that is
// published, and their visits must not be counted.
const PUBLISHED_HOST = "tech-blog-wordcloud.kishimin.workers.dev";
// Public in every page that is measured, so it is no secret.
const MEASUREMENT_ID = "G-P773QEES6J";

// The EEA, the United Kingdom and Switzerland, where a cookie needs consent first.
const CONSENT_REGIONS =
  "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO GB CH".split(
    " ",
  );

const NO_ADS = {
  ad_storage: "denied",
  ad_user_data: "denied",
  ad_personalization: "denied",
};

/** Measures the visit with Google Analytics (docs/design.md 5.1). */
export const startAnalytics = (page: MeasuredPage): void => {
  if (page.location.hostname !== PUBLISHED_HOST) {
    return;
  }
  const commands: IArguments[] = [];
  page.dataLayer = commands;
  const gtag: (...command: unknown[]) => void = function () {
    // eslint-disable-next-line prefer-rest-params -- gtag.js ignores an array, and takes only an `Arguments` object as a command
    commands.push(arguments);
  };
  // The defaults have to come before the command that measures.
  gtag("consent", "default", { ...NO_ADS, analytics_storage: "granted" });
  gtag("consent", "default", {
    ...NO_ADS,
    analytics_storage: "denied",
    region: CONSENT_REGIONS,
  });
  gtag("js", new Date());
  gtag("config", MEASUREMENT_ID);

  const script = page.document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${MEASUREMENT_ID}`;
  page.document.head.append(script);
};
