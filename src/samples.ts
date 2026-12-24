// Sample papers offered on the upload screen. Vite bundles the PDFs from test_papers/ with the site; the public
// demo backend indexes the same files at startup (DEMO_PAPERS_DIR), so opening one there is instant and free.
// Only papers whose licence allows redistribution belong here (Johnny: CC BY-NC 4.0, attribution shown in the UI).
import johnnyUrl from '../test_papers/johnny.pdf?url';

export type SamplePaper = { file: string; title: string; byline: string; url: string };

export const SAMPLE_PAPERS: SamplePaper[] = [
  { file: 'johnny.pdf', title: "Why Johnny Can't Prompt", byline: 'Zamfirescu-Pereira et al. · CHI 2023 · CC BY-NC 4.0', url: johnnyUrl },
];

/** Fetch a bundled sample and hand it over as if the learner had chosen the file. */
export async function loadSample(sample: SamplePaper): Promise<File> {
  const response = await fetch(sample.url);
  if (!response.ok) throw new Error(`Could not load the sample paper (${response.status}).`);
  return new File([await response.blob()], sample.file, { type: 'application/pdf' });
}
