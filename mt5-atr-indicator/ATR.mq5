//+------------------------------------------------------------------+
//|                                                          ATR.mq5   |
//|  اندیکاتور میانگین محدوده واقعی (Average True Range)              |
//|  ATR = میانگین متحرک محدوده واقعی (True Range) در N کندل          |
//|  True Range = max(High-Low, |High-PrevClose|, |Low-PrevClose|)    |
//|  کاربرد: حد ضرر و حد سود بر اساس نوسان واقعی بازار                 |
//|  مثال: حد ضرر = 1.5 × ATR ، حد سود = 2 × ATR                       |
//+------------------------------------------------------------------+
#property copyright "axrsami-sys"
#property link      "https://github.com/axrsami-sys/portfolio-projects"
#property version   "1.00"
#property description "ATR: Average True Range with suggested SL/TP distances (multiples of ATR)"
#property indicator_separate_window
#property indicator_buffers 1
#property indicator_plots   1

#property indicator_label1  "ATR"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrDodgerBlue
#property indicator_style1  STYLE_SOLID
#property indicator_width1  2

//--- ورودی‌ها
input group "=== تنظیمات ATR ==="
input int    InpAtrPeriod     = 14;     // دوره ATR (تعداد کندل)
input double InpSlMultiplier  = 1.5;    // ضریب حد ضرر (چند برابر ATR)
input double InpTpMultiplier  = 2.0;    // ضریب حد سود (چند برابر ATR)

input group "=== نمایش ==="
input bool   InpShowInfo      = true;   // نمایش جعبه اطلاعات روی چارت
input color  InpInfoTextColor = clrWhite; // رنگ متن جعبه اطلاعات

input group "=== هشدار ==="
input bool   InpUseAlert      = false;  // هشدار وقتی ATR از حد عبور کند
input double InpAlertLevel    = 0.0;    // سطح هشدار ATR (۰ = غیرفعال)

//--- بافر اندیکاتور
double AtrBuffer[];

//--- هندل اندیکاتور داخلی iATR
int    atr_handle = INVALID_HANDLE;
string short_name = "";
datetime last_alert_bar = 0;

//+------------------------------------------------------------------+
//| راه‌اندازی                                                        |
//+------------------------------------------------------------------+
int OnInit()
{
   atr_handle = iATR(_Symbol, _Period, InpAtrPeriod);
   if(atr_handle == INVALID_HANDLE)
   {
      Print("ATR: ساخت هندل iATR ناموفق بود.");
      return(INIT_FAILED);
   }

   short_name = "ATR(" + IntegerToString(InpAtrPeriod) + ")";
   IndicatorSetString(INDICATOR_SHORTNAME, short_name);
   IndicatorSetInteger(INDICATOR_DIGITS, _Digits);

   SetIndexBuffer(0, AtrBuffer, INDICATOR_DATA);
   PlotIndexSetInteger(0, PLOT_DRAW_BEGIN, InpAtrPeriod);
   PlotIndexSetString(0, PLOT_LABEL, short_name);
   ArraySetAsSeries(AtrBuffer, true);

   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| آزادسازی منابع                                                    |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(atr_handle != INVALID_HANDLE)
      IndicatorRelease(atr_handle);
   ObjectDelete(0, "ATR_InfoLabel");
}

//+------------------------------------------------------------------+
//| محاسبه                                                            |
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
   if(rates_total <= InpAtrPeriod)
      return(0);

   // کپی کل مقادیر ATR داخلی در بافر اندیکاتور
   int copied = CopyBuffer(atr_handle, 0, 0, rates_total, AtrBuffer);
   if(copied <= 0)
      return(0);

   if(InpShowInfo)
      UpdateInfoLabel(rates_total);

   // هشدار فقط یک‌بار در هر کندل جدید
   if(InpUseAlert && InpAlertLevel > 0.0 && rates_total > 0)
   {
      double current_atr = AtrBuffer[0];
      // time[0] زمان کندل جاری است (آرایه‌ها سری هستند) — با شروع کندل جدید عوض می‌شود
      if(current_atr > InpAlertLevel && time[0] != last_alert_bar)
      {
         last_alert_bar = time[0];
         Alert("ATR (", _Symbol, " ", EnumToString(_Period), ") از ",
               DoubleToString(InpAlertLevel, _Digits),
               " عبور کرد: ", DoubleToString(current_atr, _Digits));
      }
   }

   return(rates_total);
}

//+------------------------------------------------------------------+
//| به‌روزرسانی جعبه اطلاعات (مقدار ATR + فاصله پیشنهادی حد ضرر/سود) |
//+------------------------------------------------------------------+
void UpdateInfoLabel(const int rates_total)
{
   if(rates_total <= 0)
      return;

   double current_atr = AtrBuffer[0];
   if(current_atr == EMPTY_VALUE || current_atr <= 0.0)
      return;

   double point = _Point;
   if(point <= 0.0)
      point = 0.00001;

   double atr_points = current_atr / point;
   double sl_points  = atr_points * InpSlMultiplier;
   double tp_points  = atr_points * InpTpMultiplier;

   string text = StringFormat(
      "ATR(%d) = %s  |  SL (%.1fx) = %s pt  |  TP (%.1fx) = %s pt",
      InpAtrPeriod,
      DoubleToString(current_atr, _Digits),
      InpSlMultiplier,
      DoubleToString(sl_points, 1),
      InpTpMultiplier,
      DoubleToString(tp_points, 1)
   );

   // پنجره اندیکاتور را از روی نام کوتاه پیدا کن
   long subwindow = ChartWindowFind(0, short_name);
   if(subwindow < 0)
      subwindow = 1;

   const string label_name = "ATR_InfoLabel";
   if(ObjectFind(0, label_name) < 0)
   {
      ObjectCreate(0, label_name, OBJ_LABEL, (int)subwindow, 0, 0);
      ObjectSetInteger(0, label_name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, label_name, OBJPROP_XDISTANCE, 10);
      ObjectSetInteger(0, label_name, OBJPROP_YDISTANCE, 15);
      ObjectSetInteger(0, label_name, OBJPROP_FONTSIZE, 9);
      ObjectSetString(0, label_name, OBJPROP_FONT, "Arial");
      ObjectSetInteger(0, label_name, OBJPROP_SELECTABLE, false);
   }
   ObjectSetInteger(0, label_name, OBJPROP_COLOR, InpInfoTextColor);
   ObjectSetString(0, label_name, OBJPROP_TEXT, text);
}
//+------------------------------------------------------------------+
