//+------------------------------------------------------------------+
//|                                                          RSI.mq5   |
//|  اندیکاتور شاخص قدرت نسبی (Relative Strength Index)                |
//|  RSI = 100 - 100 / (1 + RS) ، RS = میانگین سود / میانگین زیان      |
//|  بالای ۷۰ = اشباع خرید (Overbought) ، زیر ۳۰ = اشباع فروش          |
//|  هشدار فقط روی کندل بسته‌شده: عبور از ۳۰ به بالا (سیگنال خرید) و    |
//|  عبور از ۷۰ به پایین (سیگنال فروش)                                 |
//+------------------------------------------------------------------+
#property copyright "axrsami-sys"
#property link      "https://github.com/axrsami-sys/portfolio-projects"
#property version   "1.00"
#property description "RSI: Relative Strength Index with overbought/oversold alerts on closed bars"
#property indicator_separate_window
#property indicator_buffers 1
#property indicator_plots   1
#property indicator_minimum 0
#property indicator_maximum 100

#property indicator_level1  70
#property indicator_level2  30
#property indicator_levelcolor clrSilver
#property indicator_levelstyle STYLE_DOT
#property indicator_levelwidth 1

#property indicator_label1  "RSI"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrMediumPurple
#property indicator_style1  STYLE_SOLID
#property indicator_width1  2

//--- ورودی‌ها
input group "=== تنظیمات RSI ==="
input int               InpRsiPeriod  = 14;            // دوره RSI (تعداد کندل)
input ENUM_APPLIED_PRICE InpPrice      = PRICE_CLOSE;   // قیمت مبنای محاسبه

input group "=== سطوح اشباع ==="
input double InpOverbought = 70.0;  // سطح اشباع خرید
input double InpOversold   = 30.0;  // سطح اشباع فروش

input group "=== نمایش ==="
input bool   InpShowInfo      = true;      // نمایش جعبه اطلاعات روی چارت
input color  InpInfoTextColor = clrWhite;  // رنگ متن جعبه اطلاعات

input group "=== هشدار ==="
input bool InpUseAlert = true;   // هشدار عبور از سطوح (فقط روی کندل بسته‌شده)

//--- بافر اندیکاتور
double RsiBuffer[];

//--- هندل اندیکاتور داخلی iRSI
int    rsi_handle = INVALID_HANDLE;
string short_name = "";
datetime last_alert_bar = 0;

//+------------------------------------------------------------------+
//| راه‌اندازی                                                        |
//+------------------------------------------------------------------+
int OnInit()
{
   if(InpRsiPeriod < 2)
   {
      Print("RSI: دوره باید حداقل ۲ باشد.");
      return(INIT_PARAMETERS_INCORRECT);
   }
   if(InpOverbought <= InpOversold || InpOverbought > 100.0 || InpOversold < 0.0)
   {
      Print("RSI: سطوح اشباع نامعتبر است (باید ۰ < فروش < خرید < ۱۰۰).");
      return(INIT_PARAMETERS_INCORRECT);
   }

   rsi_handle = iRSI(_Symbol, _Period, InpRsiPeriod, InpPrice);
   if(rsi_handle == INVALID_HANDLE)
   {
      Print("RSI: ساخت هندل iRSI ناموفق بود.");
      return(INIT_FAILED);
   }

   short_name = "RSI(" + IntegerToString(InpRsiPeriod) + ")";
   IndicatorSetString(INDICATOR_SHORTNAME, short_name);
   IndicatorSetInteger(INDICATOR_DIGITS, 2);

   SetIndexBuffer(0, RsiBuffer, INDICATOR_DATA);
   PlotIndexSetInteger(0, PLOT_DRAW_BEGIN, InpRsiPeriod);
   PlotIndexSetString(0, PLOT_LABEL, short_name);
   ArraySetAsSeries(RsiBuffer, true);

   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| آزادسازی منابع                                                    |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(rsi_handle != INVALID_HANDLE)
      IndicatorRelease(rsi_handle);
   ObjectDelete(0, "RSI_InfoLabel");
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
   if(rates_total <= InpRsiPeriod)
      return(0);

   // کپی کل مقادیر RSI داخلی در بافر اندیکاتور
   int copied = CopyBuffer(rsi_handle, 0, 0, rates_total, RsiBuffer);
   if(copied <= 0)
      return(0);

   if(InpShowInfo)
      UpdateInfoLabel(rates_total);

   // هشدار فقط یک‌بار در هر کندل بسته‌شده:
   // اندیس ۱ = آخرین کندل بسته‌شده ، اندیس ۲ = کندل ماقبل آن
   if(InpUseAlert && rates_total > InpRsiPeriod + 2)
   {
      double rsi_now  = RsiBuffer[1];
      double rsi_prev = RsiBuffer[2];
      if(rsi_now != EMPTY_VALUE && rsi_prev != EMPTY_VALUE
         && time[1] != last_alert_bar)
      {
         string signal = "";
         if(rsi_prev <= InpOversold && rsi_now > InpOversold)
            signal = "خرید (عبور RSI از ۳۰ به بالا)";
         else if(rsi_prev >= InpOverbought && rsi_now < InpOverbought)
            signal = "فروش (عبور RSI از ۷۰ به پایین)";

         if(signal != "")
         {
            last_alert_bar = time[1];
            Alert("RSI (", _Symbol, " ", EnumToString(_Period), ") سیگنال ",
                  signal, " — RSI = ", DoubleToString(rsi_now, 2));
         }
      }
   }

   return(rates_total);
}

//+------------------------------------------------------------------+
//| به‌روزرسانی جعبه اطلاعات (مقدار RSI + وضعیت بازار)                |
//+------------------------------------------------------------------+
void UpdateInfoLabel(const int rates_total)
{
   if(rates_total <= 0)
      return;

   double current_rsi = RsiBuffer[0];
   if(current_rsi == EMPTY_VALUE)
      return;

   string state;
   if(current_rsi >= InpOverbought)
      state = "اشباع خرید";
   else if(current_rsi <= InpOversold)
      state = "اشباع فروش";
   else
      state = "خنثی";

   string text = StringFormat(
      "RSI(%d) = %s  |  %s  (خرید: %.0f / فروش: %.0f)",
      InpRsiPeriod,
      DoubleToString(current_rsi, 2),
      state,
      InpOverbought,
      InpOversold
   );

   // پنجره اندیکاتور را از روی نام کوتاه پیدا کن
   long subwindow = ChartWindowFind(0, short_name);
   if(subwindow < 0)
      subwindow = 1;

   const string label_name = "RSI_InfoLabel";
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
