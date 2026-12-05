//+------------------------------------------------------------------+
//|                                        PivotPoints.mq5           |
//|  اندیکاتور پیوت پوینت روزانه — سطوح حمایت و مقاومت کلاسیک         |
//|  Pivot = (High + Low + Close) / 3  (کندل روزانه قبلی)            |
//|  R1 = 2*Pivot - Low   S1 = 2*Pivot - High                        |
//|  R2 = Pivot + (High - Low)   S2 = Pivot - (High - Low)           |
//|  R3 = High + 2*(Pivot - Low) S3 = Low - 2*(High - Pivot)         |
//+------------------------------------------------------------------+
#property copyright "axrsami-sys"
#property link      "https://github.com/axrsami-sys/portfolio-projects"
#property version   "1.00"
#property description "Daily Pivot Points: Pivot, R1-R3, S1-S3 from the previous daily candle"
#property indicator_chart_window
#property indicator_buffers 7
#property indicator_plots   7

#property indicator_label1  "Pivot"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrDodgerBlue
#property indicator_style1  STYLE_SOLID
#property indicator_width1  2

#property indicator_label2  "R1"
#property indicator_type2   DRAW_LINE
#property indicator_color2  clrLimeGreen
#property indicator_style2  STYLE_DASH

#property indicator_label3  "S1"
#property indicator_type3   DRAW_LINE
#property indicator_color3  clrTomato
#property indicator_style3  STYLE_DASH

#property indicator_label4  "R2"
#property indicator_type4   DRAW_LINE
#property indicator_color4  clrLimeGreen
#property indicator_style4  STYLE_DOT

#property indicator_label5  "S2"
#property indicator_type5   DRAW_LINE
#property indicator_color5  clrTomato
#property indicator_style5  STYLE_DOT

#property indicator_label6  "R3"
#property indicator_type6   DRAW_LINE
#property indicator_color6  clrDarkGreen
#property indicator_style6  STYLE_DOT

#property indicator_label7  "S3"
#property indicator_type7   DRAW_LINE
#property indicator_color7  clrDarkRed
#property indicator_style7  STYLE_DOT

//--- ورودی‌ها
input group "=== تنظیمات ==="
input int    InpLabelOffsetBars = 5;      // فاصله برچسب‌ها از کندل آخر (تعداد کندل)
input bool   InpShowLabels     = true;   // نمایش برچسب R/S روی چارت
input bool   InpUsePreviousDay = true;   // true: پیوت از کندل دیروز | false: از کندل امروز (در حال شکل‌گیری)

//--- بافرها
double PivotBuffer[];
double R1Buffer[];
double S1Buffer[];
double R2Buffer[];
double S2Buffer[];
double R3Buffer[];
double S3Buffer[];

//--- برچسب‌ها
string LabelNames[7] = {"PP_Pivot", "PP_R1", "PP_S1", "PP_R2", "PP_S2", "PP_R3", "PP_S3"};
string LabelTexts[7] = {"Pivot", "R1", "S1", "R2", "S2", "R3", "S3"};
color  LabelColors[7] = {clrDodgerBlue, clrLimeGreen, clrTomato, clrLimeGreen, clrTomato, clrDarkGreen, clrDarkRed};
double LabelValues[7];

//+------------------------------------------------------------------+
//| Custom indicator initialization function                         |
//+------------------------------------------------------------------+
int OnInit()
{
   SetIndexBuffer(0, PivotBuffer, INDICATOR_DATA);
   SetIndexBuffer(1, R1Buffer, INDICATOR_DATA);
   SetIndexBuffer(2, S1Buffer, INDICATOR_DATA);
   SetIndexBuffer(3, R2Buffer, INDICATOR_DATA);
   SetIndexBuffer(4, S2Buffer, INDICATOR_DATA);
   SetIndexBuffer(5, R3Buffer, INDICATOR_DATA);
   SetIndexBuffer(6, S3Buffer, INDICATOR_DATA);

   PlotIndexSetInteger(0, PLOT_DRAW_BEGIN, 1);
   PlotIndexSetInteger(1, PLOT_DRAW_BEGIN, 1);
   PlotIndexSetInteger(2, PLOT_DRAW_BEGIN, 1);
   PlotIndexSetInteger(3, PLOT_DRAW_BEGIN, 1);
   PlotIndexSetInteger(4, PLOT_DRAW_BEGIN, 1);
   PlotIndexSetInteger(5, PLOT_DRAW_BEGIN, 1);
   PlotIndexSetInteger(6, PLOT_DRAW_BEGIN, 1);

   IndicatorSetString(INDICATOR_SHORTNAME, "Daily Pivot Points");
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| حذف برچسب‌ها هنگام خروج                                          |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   for(int i = 0; i < 7; i++)
      ObjectDelete(0, LabelNames[i]);
}

//+------------------------------------------------------------------+
//| محاسبه سطوح از کندل روزانه                                       |
//+------------------------------------------------------------------+
void CalcLevels(const double high, const double low, const double close,
                double &pivot, double &r1, double &s1,
                double &r2, double &s2, double &r3, double &s3)
{
   pivot = (high + low + close) / 3.0;
   r1 = 2.0 * pivot - low;
   s1 = 2.0 * pivot - high;
   r2 = pivot + (high - low);
   s2 = pivot - (high - low);
   r3 = high + 2.0 * (pivot - low);
   s3 = low - 2.0 * (high - pivot);
}

//+------------------------------------------------------------------+
//| به‌روزرسانی برچسب یک سطح                                         |
//+------------------------------------------------------------------+
void UpdateLabel(const int idx, const double value, const datetime time)
{
   if(!InpShowLabels)
      return;
   const string name = LabelNames[idx];
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_TEXT, 0, time, value);
      ObjectSetString(0, name, OBJPROP_FONT, "Arial");
      ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 9);
      ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT);
   }
   ObjectSetDouble(0, name, OBJPROP_PRICE, value);
   ObjectSetInteger(0, name, OBJPROP_TIME, time);
   ObjectSetString(0, name, OBJPROP_TEXT,
                   LabelTexts[idx] + " " + DoubleToString(value, _Digits));
   ObjectSetInteger(0, name, OBJPROP_COLOR, LabelColors[idx]);
}

//+------------------------------------------------------------------+
//| Custom indicator iteration function                              |
//+------------------------------------------------------------------+
int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
{
   if(rates_total < 2)
      return 0;

   //--- کندل روزانه مرجع: دیروز (شاخص 1 در تایم‌فریم روزانه) یا امروز
   const int shift = InpUsePreviousDay ? 1 : 0;
   double dHigh  = iHigh(_Symbol, PERIOD_D1, shift);
   double dLow   = iLow(_Symbol, PERIOD_D1, shift);
   double dClose = iClose(_Symbol, PERIOD_D1, shift);
   if(dHigh <= 0.0 || dLow <= 0.0 || dClose <= 0.0)
      return rates_total;

   double pivot, r1, s1, r2, s2, r3, s3;
   CalcLevels(dHigh, dLow, dClose, pivot, r1, s1, r2, s2, r3, s3);

   //--- رسم خطوط افقی در تمام کندل‌های چارت
   for(int i = 0; i < rates_total; i++)
   {
      PivotBuffer[i] = pivot;
      R1Buffer[i]    = r1;
      S1Buffer[i]    = s1;
      R2Buffer[i]    = r2;
      S2Buffer[i]    = s2;
      R3Buffer[i]    = r3;
      S3Buffer[i]    = s3;
   }

   LabelValues[0] = pivot;
   LabelValues[1] = r1;
   LabelValues[2] = s1;
   LabelValues[3] = r2;
   LabelValues[4] = s2;
   LabelValues[5] = r3;
   LabelValues[6] = s3;

   //--- برچسب‌ها چند کندل بعد از آخرین کندل
   const datetime labelTime = time[rates_total - 1]
      + (datetime)(InpLabelOffsetBars * PeriodSeconds());
   for(int i = 0; i < 7; i++)
      UpdateLabel(i, LabelValues[i], labelTime);

   return rates_total;
}
//+------------------------------------------------------------------+
