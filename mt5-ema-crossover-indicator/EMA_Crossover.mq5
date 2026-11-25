//+------------------------------------------------------------------+
//|                                  EMA Crossover Indicator.mq5     |
//|  اندیکاتور کراس میانگین متحرک نمایی (EMA) با فلش و هشدار          |
//|  سیگنال خرید: کراس EMA سریع به بالای EMA کند                      |
//|  سیگنال فروش: کراس EMA سریع به پایین EMA کند                      |
//+------------------------------------------------------------------+
#property copyright "Portfolio Project"
#property version   "1.00"
#property indicator_chart_window
#property indicator_buffers 4
#property indicator_plots   4

//--- خط EMA سریع
#property indicator_label1  "EMA Fast"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrDodgerBlue
#property indicator_style1  STYLE_SOLID
#property indicator_width1  2
//--- خط EMA کند
#property indicator_label2  "EMA Slow"
#property indicator_type2   DRAW_LINE
#property indicator_color2  clrOrange
#property indicator_style2  STYLE_SOLID
#property indicator_width2  2
//--- فلش خرید
#property indicator_label3  "Buy"
#property indicator_type3   DRAW_ARROW
#property indicator_color3  clrLimeGreen
#property indicator_style3  STYLE_SOLID
#property indicator_width3  2
//--- فلش فروش
#property indicator_label4  "Sell"
#property indicator_type4   DRAW_ARROW
#property indicator_color4  clrRed
#property indicator_style4  STYLE_SOLID
#property indicator_width4  2

//--- ورودی‌ها
input int    InpFastPeriod   = 9;     // دوره EMA سریع
input int    InpSlowPeriod   = 21;    // دوره EMA کند
input bool   InpAlerts       = true;  // هشدار صوتی/متنی هنگام سیگنال
input bool   InpPushNotify   = false; // ارسال نوتیفیکیشن موبایل
input bool   InpShowArrows   = true;  // نمایش فلش سیگنال روی چارت

//--- بافرهای اندیکاتور
double FastBuffer[];
double SlowBuffer[];
double BuyBuffer[];
double SellBuffer[];

//--- هندل‌های iMA
int    fastHandle = INVALID_HANDLE;
int    slowHandle = INVALID_HANDLE;

//--- زمان آخرین کندلی که برایش هشدار داده شده (جلوگیری از هشدار تکراری)
datetime lastAlertBarTime = 0;

//+------------------------------------------------------------------+
//| راه‌اندازی اندیکاتور                                            |
//+------------------------------------------------------------------+
int OnInit()
{
   if(InpFastPeriod <= 0 || InpSlowPeriod <= 0)
   {
      Print("دوره EMA باید بزرگ‌تر از صفر باشد.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpFastPeriod >= InpSlowPeriod)
   {
      Print("هشدار: دوره EMA سریع باید کوچک‌تر از دوره EMA کند باشد.");
      return INIT_PARAMETERS_INCORRECT;
   }

   SetIndexBuffer(0, FastBuffer, INDICATOR_DATA);
   SetIndexBuffer(1, SlowBuffer, INDICATOR_DATA);
   SetIndexBuffer(2, BuyBuffer,  INDICATOR_DATA);
   SetIndexBuffer(3, SellBuffer, INDICATOR_DATA);

   PlotIndexSetDouble(2, PLOT_EMPTY_VALUE, 0.0);
   PlotIndexSetDouble(3, PLOT_EMPTY_VALUE, 0.0);
   PlotIndexSetInteger(2, PLOT_ARROW, 233); // فلش رو به بالا (Wingdings)
   PlotIndexSetInteger(3, PLOT_ARROW, 234); // فلش رو به پایین (Wingdings)

   IndicatorSetInteger(INDICATOR_DIGITS, _Digits);
   IndicatorSetString(INDICATOR_SHORTNAME,
      StringFormat("EMA Crossover (%d/%d)", InpFastPeriod, InpSlowPeriod));

   fastHandle = iMA(_Symbol, _Period, InpFastPeriod, 0, MODE_EMA, PRICE_CLOSE);
   slowHandle = iMA(_Symbol, _Period, InpSlowPeriod, 0, MODE_EMA, PRICE_CLOSE);
   if(fastHandle == INVALID_HANDLE || slowHandle == INVALID_HANDLE)
   {
      Print("ساخت هندل iMA ناموفق بود.");
      return INIT_FAILED;
   }
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| آزادسازی هندل‌ها                                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(fastHandle != INVALID_HANDLE) IndicatorRelease(fastHandle);
   if(slowHandle != INVALID_HANDLE) IndicatorRelease(slowHandle);
}

//+------------------------------------------------------------------+
//| محاسبه اندیکاتور                                                 |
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
   if(rates_total < InpSlowPeriod + 2)
      return 0;

   //--- کپی مقادیر EMA در بافرهای خط
   if(CopyBuffer(fastHandle, 0, 0, rates_total, FastBuffer) < rates_total)
      return prev_calculated;
   if(CopyBuffer(slowHandle, 0, 0, rates_total, SlowBuffer) < rates_total)
      return prev_calculated;

   //--- از اولین کندل معتبر شروع می‌کنیم؛ کندل در حال شکل‌گیری (آخرین) بررسی نمی‌شود
   int start = (prev_calculated == 0) ? InpSlowPeriod : prev_calculated - 1;
   if(start < 1) start = 1;

   for(int i = start; i < rates_total - 1; i++)
   {
      bool crossUp   = (FastBuffer[i - 1] <= SlowBuffer[i - 1]) && (FastBuffer[i] > SlowBuffer[i]);
      bool crossDown = (FastBuffer[i - 1] >= SlowBuffer[i - 1]) && (FastBuffer[i] < SlowBuffer[i]);

      BuyBuffer[i]  = 0.0;
      SellBuffer[i] = 0.0;
      if(!InpShowArrows)
         continue;

      double range = high[i] - low[i];
      if(range <= 0.0)
         range = SymbolInfoDouble(_Symbol, SYMBOL_POINT) * 10;

      if(crossUp)
         BuyBuffer[i] = low[i] - range * 0.3;   // فلش خرید زیر کف کندل
      else if(crossDown)
         SellBuffer[i] = high[i] + range * 0.3; // فلش فروش بالای سقف کندل
   }

   //--- هشدار فقط برای آخرین کندل بسته‌شده و فقط یک بار برای هر کندل
   int lastClosed = rates_total - 2;
   if(lastClosed >= 1 && time[lastClosed] != lastAlertBarTime)
   {
      bool crossUp   = (FastBuffer[lastClosed - 1] <= SlowBuffer[lastClosed - 1]) && (FastBuffer[lastClosed] > SlowBuffer[lastClosed]);
      bool crossDown = (FastBuffer[lastClosed - 1] >= SlowBuffer[lastClosed - 1]) && (FastBuffer[lastClosed] < SlowBuffer[lastClosed]);
      if(crossUp || crossDown)
      {
         lastAlertBarTime = time[lastClosed];
         if(InpAlerts)
         {
            Alert(StringFormat("%s | EMA Crossover %s | %s %s",
               _Symbol,
               crossUp ? "BUY ↑" : "SELL ↓",
               EnumToString((ENUM_TIMEFRAMES)_Period),
               TimeToString(time[lastClosed], TIME_DATE | TIME_MINUTES)));
         }
         if(InpPushNotify)
         {
            SendNotification(StringFormat("%s EMA Crossover %s on %s",
               _Symbol,
               crossUp ? "BUY" : "SELL",
               EnumToString((ENUM_TIMEFRAMES)_Period)));
         }
      }
   }

   return rates_total;
}
//+------------------------------------------------------------------+
