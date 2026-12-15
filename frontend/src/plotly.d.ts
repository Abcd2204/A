declare module "plotly.js-basic-dist-min" {
  const Plotly: {
    newPlot(node: HTMLElement, data: object[], layout: object, config: object): Promise<void>;
    purge(node: HTMLElement): void;
    Plots: { resize(node: HTMLElement): void };
  };
  export default Plotly;
}
