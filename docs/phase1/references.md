# 文獻與核對路徑

[研究計劃](README.md) · [36 項方法](models.md) · [驗證設計](validation.md)

下列原始研究、教材及實作文件用來界定方法和限制。研究其他資產、較長持有期或非金融資料的結果不能直接證明 MNQ 日內盈利。本輪可以讀取公開 GitHub 文件並核對部分書目，未逐篇連線查閱全文。DOI、作者稿、出版社或卷期頁碼供讀者覆核。以下沒有引用未驗證的績效數字。

## S．統計模型

- S1　Poterba & Summers（1988），[Mean Reversion in Stock Prices](https://doi.org/10.1016/0304-405X(88)90021-9)。長期股票研究，不能據此推導分鐘回復。
- S2　Moskowitz, Ooi & Pedersen（2012），[Time Series Momentum](https://doi.org/10.1016/j.jfineco.2011.11.003)。研究多個期貨市場的較長周期。
- S3　Gatev, Goetzmann & Rouwenhorst（2006），[Pairs Trading](https://doi.org/10.1093/rfs/hhj020)。股票配對與交易摩擦。
- S4　Engle & Granger（1987），[Co-integration and Error Correction](https://doi.org/10.2307/1913236)。
- S5　Uhlenbeck & Ornstein（1930），[On the Theory of the Brownian Motion](https://doi.org/10.1103/PhysRev.36.823)。隨機過程基礎。
- S6　Kalman（1960），[A New Approach to Linear Filtering and Prediction Problems](https://doi.org/10.1115/1.3662552)。
- S7　Hyndman & Athanasopoulos（2021），[Forecasting: Principles and Practice 第三版，第九章 ARIMA](https://otexts.com/fpp3/arima.html)。
- S8　Bollerslev（1986），[Generalized Autoregressive Conditional Heteroskedasticity](https://doi.org/10.1016/0304-4076(86)90063-1)。

## M．機器學習

- M1　Gu, Kelly & Xiu（2020），[Empirical Asset Pricing via Machine Learning](https://doi.org/10.1093/rfs/hhaa009)。美股橫截面比較。Ridge 另見 Hoerl & Kennard（1970），[Ridge Regression](https://doi.org/10.1080/00401706.1970.10488634)。
- M2　Cox（1958），[The Regression Analysis of Binary Sequences](https://doi.org/10.1111/j.2517-6161.1958.tb00292.x)。
- M3　Zou & Hastie（2005），[Regularization and Variable Selection via the Elastic Net](https://doi.org/10.1111/j.1467-9868.2005.00503.x)。
- M4　Breiman（2001），[Random Forests](https://doi.org/10.1023/A:1010933404324)。
- M5　Chen & Guestrin（2016），[XGBoost](https://doi.org/10.1145/2939672.2939785)。
- M6　Ke 等（2017），[LightGBM](https://proceedings.neurips.cc/paper/2017/hash/6449f44a102fde848669bdd9eb6b76fa-Abstract.html)，NeurIPS。
- M7　Prokhorenkova 等（2018），[CatBoost](https://arxiv.org/abs/1706.09516)，NeurIPS。
- M8　Cortes & Vapnik（1995），[Support-Vector Networks](https://doi.org/10.1007/BF00994018)。

## D．深度學習

- D1　Hochreiter & Schmidhuber（1997），[Long Short-Term Memory](https://doi.org/10.1162/neco.1997.9.8.1735)。
- D2　Cho 等（2014），[Learning Phrase Representations Using RNN Encoder–Decoder](https://doi.org/10.3115/v1/D14-1179)。
- D3　Bai, Kolter & Koltun（2018），[An Empirical Evaluation of Generic Convolutional and Recurrent Networks for Sequence Modeling](https://arxiv.org/abs/1803.01271)。
- D4　Vaswani 等（2017），[Attention Is All You Need](https://arxiv.org/abs/1706.03762)。
- D5　Lim 等（2021），[Temporal Fusion Transformers for Interpretable Multi-horizon Time Series Forecasting](https://arxiv.org/abs/1912.09363)。
- D6　Zeng 等（2023），[Are Transformers Effective for Time Series Forecasting?](https://arxiv.org/abs/2205.13504)。比較線性基準的反例，並非金融利潤測試。

## R．市場狀態

- R1　Hamilton（1989），[A New Approach to the Economic Analysis of Nonstationary Time Series and the Business Cycle](https://doi.org/10.2307/1912559)。參閱 Rabiner（1989），[A Tutorial on Hidden Markov Models](https://doi.org/10.1109/5.18626)。
- R2　McLachlan & Peel（2000），[Finite Mixture Models](https://doi.org/10.1002/0471721182)。
- R3　Adams & MacKay（2007），[Bayesian Online Changepoint Detection](https://arxiv.org/abs/0710.3742)，預印本。

## P．組合

- P1　Markowitz（1952），[Portfolio Selection](https://doi.org/10.1111/j.1540-6261.1952.tb01525.x)。
- P2　Maillard, Roncalli & Teïletche（2010），[The Properties of Equally Weighted Risk Contribution Portfolios](https://doi.org/10.3905/jpm.2010.36.4.060)。
- P3　López de Prado（2016），[Building Diversified Portfolios that Outperform Out of Sample](https://ssrn.com/abstract=2708678)。
- P4　Black & Litterman（1992），[Global Portfolio Optimization](https://doi.org/10.2469/faj.v48.n5.28)。
- P5　Rockafellar & Uryasev（2000），[Optimization of Conditional Value-at-Risk](https://doi.org/10.21314/JOR.2000.038)。
- P6　DeMiguel, Garlappi & Uppal（2009），[Optimal Versus Naive Diversification](https://doi.org/10.1093/rfs/hhm075)。比較簡單權重與複雜配置。

## A．微觀結構與替代資料

- A1　Cont, Kukanov & Stoikov（2014），[The Price Impact of Order Book Events](https://doi.org/10.1093/jjfinec/nbt003)。
- A2　Admati & Pfleiderer（1988），[A Theory of Intraday Patterns](https://doi.org/10.1093/rfs/1.1.3)。成交量與流動性具有日內季節性。
- A3　Tetlock（2007），[Giving Content to Investor Sentiment](https://doi.org/10.1111/j.1540-6261.2007.01232.x)。
- A4　Andersen, Bollerslev, Diebold & Vega（2007），Real-Time Price Discovery in Global Stock, Bond and Foreign Exchange Markets，Journal of International Economics，73(2)，251–277。
- A5　Lo & MacKinlay（1990），[When Are Contrarian Profits Due to Stock Market Overreaction?](https://doi.org/10.1093/rfs/3.2.175)。
- A6　Amihud（2002），[Illiquidity and Stock Returns](https://doi.org/10.1016/S1386-4181(01)00024-6)。低頻流動性代理不能取代即時報價。

## E．組合及樣本外驗證

- E1　Wolpert（1992），[Stacked Generalization](https://doi.org/10.1016/S0893-6080(05)80023-1)。
- E2　Hoeting 等（1999），[Bayesian Model Averaging](https://doi.org/10.1214/ss/1009212519)。
- E3　Jacobs 等（1991），[Adaptive Mixtures of Local Experts](https://doi.org/10.1162/neco.1991.3.1.79)。
- E4　Künsch（1989），[The Jackknife and the Bootstrap for General Stationary Observations](https://doi.org/10.1214/aos/1176347265)。
- E5　White（2000），[A Reality Check for Data Snooping](https://doi.org/10.1111/1468-0262.00152)。
- E6　Bailey & López de Prado（2014），[The Deflated Sharpe Ratio](https://doi.org/10.3905/jpm.2014.40.5.094)。
- E7　Bailey、Borwein、López de Prado、Zhu，[The Probability of Backtest Overfitting](https://ssrn.com/abstract=2326253)。
- E8　Lo（2002），[The Statistics of Sharpe Ratios](https://doi.org/10.2469/faj.v58.n4.2453)。

## 來源使用範圍

本輪經 GitHub 查閱 [scikit-learn 線性模型](https://github.com/scikit-learn/scikit-learn/blob/main/doc/modules/linear_model.rst)、[集成方法](https://github.com/scikit-learn/scikit-learn/blob/main/doc/modules/ensemble.rst)、[XGBoost 引用資料](https://github.com/dmlc/xgboost/blob/master/CITATION)、[CatBoost](https://github.com/catboost/catboost)、[TCN 作者資料](https://github.com/locuslab/TCN)、[TFT 作者資料](https://github.com/google-research/google-research/tree/master/tft)、[HMM 教程](https://github.com/hmmlearn/hmmlearn/blob/main/doc/source/tutorial.rst) 及 [PyPortfolioOpt 組合方法](https://github.com/PyPortfolio/PyPortfolioOpt/blob/main/docs/OtherOptimizers.rst)。這些是方法或來源核對，沒有從中取得交易績效。

實作前核對 [CME 合約規格](https://www.cmegroup.com/markets/equities/nasdaq/micro-e-mini-nasdaq-100.contractSpecs.html)、[BLS 發布日程](https://www.bls.gov/schedule/)、[FOMC 歷史及未來日程](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) 及實際計劃的當時生效條款。這些是待核對的入口。交易所合約規格不能證明某家公司的購買力、費用或自動化許可。
