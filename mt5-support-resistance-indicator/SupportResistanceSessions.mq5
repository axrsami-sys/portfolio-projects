//+------------------------------------------------------------------+
//|                                  SupportResistanceSessions.mq5   |
//|                                                         Emi Sami |
//|  Support / resistance levels with touch counts, plus shaded      |
//|  boxes for the Asian, London and New York trading sessions.      |
//|                                                                  |
//|  Chart analysis tool only. It does not open trades, does not     |
//|  send trading signals and does not predict prices. Test it on    |
//|  a demo account first before using it on a live chart.           |
//+------------------------------------------------------------------+
#property copyright "Emi Sami"
#property version   "1.00"
#property description "Support and resistance levels with touch counts"
#property description "plus Asian, London and New York session boxes."
#property description "Chart analysis tool only. Test on a demo account first."
#property indicator_chart_window
#property indicator_buffers 0
#property indicator_plots 0

//--- input parameters
input group "Support / Resistance"
input int             InpLookbackBars    = 200;                   // Lookback bars for level detection
input int             InpSwingStrength   = 3;                     // Bars on each side of a swing high/low
input int             InpMinTouches      = 2;                     // Minimum touches for a level to show
input int             InpMaxLevels       = 8;                     // Maximum levels drawn
input int             InpTolerancePoints = 15;                    // Level tolerance in points
input color           InpSupportColor    = clrDodgerBlue;         // Support line color
input color           InpResistanceColor = clrTomato;             // Resistance line color
input ENUM_LINE_STYLE InpLineStyle       = STYLE_DASH;            // Level line style
input int             InpLineWidth       = 1;                     // Level line width (1-5)
input bool            InpShowLevelLabels = true;                  // Show level labels (price + touches)
input int             InpLabelFontSize   = 8;                     // Label font size
input string          InpLabelFont       = "Arial";               // Label font

input group "Trading Sessions (server time)"
input bool  InpShowSessions        = true;                        // Show session boxes
input int   InpSessionDays         = 5;                           // Days back to draw sessions
input int   InpAsiaStartHour       = 0;                           // Asian session start hour (0-23)
input int   InpAsiaEndHour         = 9;                           // Asian session end hour (0-23)
input color InpAsiaColor           = clrLightBlue;                // Asian session color
input int   InpLondonStartHour     = 8;                           // London session start hour (0-23)
input int   InpLondonEndHour       = 16;                          // London session end hour (0-23)
input color InpLondonColor         = clrLightGoldenrodYellow;     // London session color
input int   InpNewYorkStartHour    = 13;                          // New York session start hour (0-23)
input int   InpNewYorkEndHour      = 22;                          // New York session end hour (0-23)
input color InpNewYorkColor        = clrMistyRose;                // New York session color
input int   InpSessionTransparency = 80;                          // Session fill transparency (0-100)
input bool  InpShowSessionLabels   = true;                        // Show session name labels

//--- Unique prefix for every object created by this indicator.
//--- Cleanup deletes ONLY objects whose name starts with this prefix,
//--- so the user's own drawings are never touched.
const string OBJ_PREFIX = "SRS_";

datetime g_lastBarTime = 0;   // open time of the last bar seen

//--- One detected level.
struct LevelInfo
  {
   double price;         // level price
   int    touches;       // how many bars touched the level
   bool   isResistance;  // true when the level is above the current price
  };

//+------------------------------------------------------------------+
//| Clamp an integer into a range.                                   |
//+------------------------------------------------------------------+
int ClampInt(const int value, const int minValue, const int maxValue)
  {
   return(MathMax(minValue, MathMin(maxValue, value)));
  }

//+------------------------------------------------------------------+
//| Clamp an hour value into the 0-23 range.                         |
//+------------------------------------------------------------------+
int ClampHour(const int hour)
  {
   return(ClampInt(hour, 0, 23));
  }

//+------------------------------------------------------------------+
//| Delete every chart object created by this indicator, and only    |
//| those (matched by the unique name prefix).                       |
//+------------------------------------------------------------------+
void DeleteOwnObjects()
  {
   ObjectsDeleteAll(0, OBJ_PREFIX);
  }

//+------------------------------------------------------------------+
//| Current chart background color, used as the blend target for     |
//| the session-box transparency effect.                             |
//+------------------------------------------------------------------+
color ChartBackgroundColor()
  {
   return((color)ChartGetInteger(0, CHART_COLOR_BACKGROUND));
  }

//+------------------------------------------------------------------+
//| Blend a color toward the chart background. MQL5 chart objects    |
//| have no alpha channel, so transparency is simulated by mixing    |
//| the session color with the background color:                     |
//|   0   = solid session color, 100 = invisible (background color). |
//+------------------------------------------------------------------+
color BlendColor(const color source, const color background, const int transparencyPct)
  {
   const int t   = ClampInt(transparencyPct, 0, 100);
   const int src = (int)source;
   const int bg  = (int)background;
   const int r   = (((src) & 0xFF) * (100 - t) + ((bg) & 0xFF) * t) / 100;
   const int g   = (((src >> 8) & 0xFF) * (100 - t) + ((bg >> 8) & 0xFF) * t) / 100;
   const int b   = (((src >> 16) & 0xFF) * (100 - t) + ((bg >> 16) & 0xFF) * t) / 100;
   return((color)((b << 16) | (g << 8) | r));
  }

//+------------------------------------------------------------------+
//| True when bar "index" is a swing high: its high is not lower     |
//| than the high of any of the "strength" bars on either side.      |
//+------------------------------------------------------------------+
bool IsSwingHigh(const double &high[], const int index, const int strength)
  {
   for(int k = 1; k <= strength; k++)
     {
      if(high[index] < high[index - k] || high[index] < high[index + k])
         return(false);
     }
   return(true);
  }

//+------------------------------------------------------------------+
//| True when bar "index" is a swing low: its low is not higher      |
//| than the low of any of the "strength" bars on either side.       |
//+------------------------------------------------------------------+
bool IsSwingLow(const double &low[], const int index, const int strength)
  {
   for(int k = 1; k <= strength; k++)
     {
      if(low[index] > low[index - k] || low[index] > low[index + k])
         return(false);
     }
   return(true);
  }

//+------------------------------------------------------------------+
//| Group nearby swing prices into levels. Swings within "tolerance" |
//| of each other form one level priced at their average. A level    |
//| is kept only when at least "minTouches" bars in the window       |
//| traded through its tolerance band.                               |
//+------------------------------------------------------------------+
void ClusterSwings(const double &swings[], const double &high[], const double &low[],
                   const int first, const int last, const double tolerance,
                   const int minTouches, const double closePrice, LevelInfo &found[])
  {
   const int total = ArraySize(swings);
   if(total == 0)
      return;

//--- sort a copy of the swing prices from low to high
   double sorted[];
   ArrayResize(sorted, total);
   for(int i = 0; i < total; i++)
      sorted[i] = swings[i];
   ArraySort(sorted);

   int i = 0;
   while(i < total)
     {
      double sum   = sorted[i];
      int    count = 1;
      int    j     = i + 1;
      while(j < total && sorted[j] - sorted[i] <= tolerance)
        {
         sum += sorted[j];
         count++;
         j++;
        }
      const double levelPrice = sum / count;

      //--- count bars whose range overlaps the level's tolerance band
      int touches = 0;
      for(int b = first; b <= last; b++)
        {
         if(high[b] >= levelPrice - tolerance && low[b] <= levelPrice + tolerance)
            touches++;
        }

      if(touches >= minTouches)
        {
         LevelInfo level;
         level.price        = NormalizeDouble(levelPrice, _Digits);
         level.touches      = touches;
         level.isResistance = (levelPrice > closePrice);
         const int n = ArraySize(found);
         ArrayResize(found, n + 1);
         found[n] = level;
        }
      i = j;
     }
  }

//+------------------------------------------------------------------+
//| Sort levels by touch count, strongest first (insertion sort;     |
//| the list is short, so a simple sort is enough).                  |
//+------------------------------------------------------------------+
void SortLevelsByTouches(LevelInfo &levels[])
  {
   const int total = ArraySize(levels);
   for(int i = 1; i < total; i++)
     {
      LevelInfo key = levels[i];
      int j = i - 1;
      while(j >= 0 && levels[j].touches < key.touches)
        {
         levels[j + 1] = levels[j];
         j--;
        }
      levels[j + 1] = key;
     }
  }

//+------------------------------------------------------------------+
//| Detect support/resistance levels over the lookback window.       |
//| Returns the number of levels kept, strongest first.              |
//+------------------------------------------------------------------+
int FindLevels(const double &high[], const double &low[], const int rates_total,
               const double closePrice, LevelInfo &levels[])
  {
   ArrayResize(levels, 0);

   const int    strength   = ClampInt(InpSwingStrength, 1, 10);
   const int    lookback   = ClampInt(InpLookbackBars, 20, rates_total);
   const int    maxLevels  = ClampInt(InpMaxLevels, 1, 20);
   const int    minTouches = MathMax(1, InpMinTouches);
   const double tolerance  = MathMax(1, InpTolerancePoints) * _Point;

   const int first = rates_total - lookback;  // first bar of the window
   const int last  = rates_total - 2;         // last CLOSED bar (forming bar excluded)
   if(last - first < 2 * strength + 1)
      return(0);

//--- 1. collect swing highs and lows (closed bars only)
   double swingsHigh[];
   double swingsLow[];
   for(int i = first + strength; i <= last - strength; i++)
     {
      if(IsSwingHigh(high, i, strength))
        {
         const int n = ArraySize(swingsHigh);
         ArrayResize(swingsHigh, n + 1);
         swingsHigh[n] = high[i];
        }
      if(IsSwingLow(low, i, strength))
        {
         const int n = ArraySize(swingsLow);
         ArrayResize(swingsLow, n + 1);
         swingsLow[n] = low[i];
        }
     }

//--- 2. cluster nearby swings into levels and count their touches
   LevelInfo found[];
   ClusterSwings(swingsHigh, high, low, first, last, tolerance, minTouches, closePrice, found);
   ClusterSwings(swingsLow, high, low, first, last, tolerance, minTouches, closePrice, found);

//--- 3. strongest first; drop levels that sit on top of a stronger one
   SortLevelsByTouches(found);
   const int foundTotal = ArraySize(found);
   for(int i = 0; i < foundTotal && ArraySize(levels) < maxLevels; i++)
     {
      bool tooClose = false;
      for(int k = 0; k < ArraySize(levels); k++)
        {
         if(MathAbs(found[i].price - levels[k].price) <= tolerance)
           {
            tooClose = true;
            break;
           }
        }
      if(!tooClose)
        {
         const int n = ArraySize(levels);
         ArrayResize(levels, n + 1);
         levels[n] = found[i];
        }
     }
   return(ArraySize(levels));
  }

//+------------------------------------------------------------------+
//| Draw the level lines and their labels. Labels use plain ASCII    |
//| text only ("R 1.08542 (3x)"), which any chart font renders.      |
//+------------------------------------------------------------------+
void DrawLevels(const LevelInfo &levels[], const datetime labelTime)
  {
   const int total = ArraySize(levels);
   for(int i = 0; i < total; i++)
     {
      const color  lineColor = levels[i].isResistance ? InpResistanceColor : InpSupportColor;
      const string lineName  = OBJ_PREFIX + "L" + IntegerToString(i);
      if(ObjectCreate(0, lineName, OBJ_HLINE, 0, 0, levels[i].price))
        {
         ObjectSetInteger(0, lineName, OBJPROP_COLOR, lineColor);
         ObjectSetInteger(0, lineName, OBJPROP_STYLE, InpLineStyle);
         ObjectSetInteger(0, lineName, OBJPROP_WIDTH, ClampInt(InpLineWidth, 1, 5));
         ObjectSetInteger(0, lineName, OBJPROP_BACK, false);
         ObjectSetInteger(0, lineName, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, lineName, OBJPROP_HIDDEN, true);
        }

      if(!InpShowLevelLabels)
         continue;

      const string labelName = OBJ_PREFIX + "LT" + IntegerToString(i);
      const string labelText = (levels[i].isResistance ? "R " : "S ")
                               + DoubleToString(levels[i].price, _Digits)
                               + " (" + IntegerToString(levels[i].touches) + "x)";
      if(ObjectCreate(0, labelName, OBJ_TEXT, 0, labelTime, levels[i].price))
        {
         ObjectSetString(0, labelName, OBJPROP_TEXT, labelText);
         ObjectSetString(0, labelName, OBJPROP_FONT, InpLabelFont);
         ObjectSetInteger(0, labelName, OBJPROP_FONTSIZE, ClampInt(InpLabelFontSize, 7, 16));
         ObjectSetInteger(0, labelName, OBJPROP_COLOR, lineColor);
         ObjectSetInteger(0, labelName, OBJPROP_ANCHOR, ANCHOR_LEFT);
         ObjectSetInteger(0, labelName, OBJPROP_BACK, false);
         ObjectSetInteger(0, labelName, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, labelName, OBJPROP_HIDDEN, true);
        }
     }
  }

//+------------------------------------------------------------------+
//| Draw one session box (filled rectangle behind the candles) and   |
//| its name label for a single day. A session whose end hour is     |
//| not later than its start hour is treated as running past         |
//| midnight. Sessions that have not started yet are skipped.        |
//+------------------------------------------------------------------+
void DrawOneSession(const string tag, const string label, const datetime dayStart,
                    const int startHour, const int endHour, const color sessionColor,
                    const datetime lastBarTime, const double topPrice,
                    const double bottomPrice, const color bgColor, const int dayIndex)
  {
   datetime sessionStart = dayStart + startHour * 3600;
   datetime sessionEnd   = dayStart + endHour * 3600;
   if(sessionEnd <= sessionStart)
      sessionEnd += 86400;                        // session runs past midnight
   if(sessionStart > lastBarTime)
      return;                                     // session has not started yet

   const string boxName   = OBJ_PREFIX + "SES_" + tag + "_" + IntegerToString(dayIndex);
   const color  fillColor = BlendColor(sessionColor, bgColor, InpSessionTransparency);
   if(ObjectCreate(0, boxName, OBJ_RECTANGLE, 0, sessionStart, topPrice, sessionEnd, bottomPrice))
     {
      ObjectSetInteger(0, boxName, OBJPROP_COLOR, fillColor);
      ObjectSetInteger(0, boxName, OBJPROP_STYLE, STYLE_SOLID);
      ObjectSetInteger(0, boxName, OBJPROP_WIDTH, 1);
      ObjectSetInteger(0, boxName, OBJPROP_FILL, true);
      ObjectSetInteger(0, boxName, OBJPROP_BACK, true);
      ObjectSetInteger(0, boxName, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, boxName, OBJPROP_HIDDEN, true);
     }

   if(!InpShowSessionLabels)
      return;

   const string labelName = OBJ_PREFIX + "SEST_" + tag + "_" + IntegerToString(dayIndex);
   if(ObjectCreate(0, labelName, OBJ_TEXT, 0, sessionStart + 60, topPrice))
     {
      ObjectSetString(0, labelName, OBJPROP_TEXT, label);
      ObjectSetString(0, labelName, OBJPROP_FONT, InpLabelFont);
      ObjectSetInteger(0, labelName, OBJPROP_FONTSIZE, ClampInt(InpLabelFontSize, 7, 16));
      ObjectSetInteger(0, labelName, OBJPROP_COLOR, clrDimGray);
      ObjectSetInteger(0, labelName, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
      ObjectSetInteger(0, labelName, OBJPROP_BACK, false);
      ObjectSetInteger(0, labelName, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, labelName, OBJPROP_HIDDEN, true);
     }
  }

//+------------------------------------------------------------------+
//| Draw the Asian, London and New York boxes for the last few       |
//| days. Saturdays and Sundays are skipped (no trading sessions).   |
//+------------------------------------------------------------------+
void DrawSessions(const datetime &time[], const int rates_total,
                  const double topPrice, const double bottomPrice)
  {
   const int      days        = ClampInt(InpSessionDays, 1, 30);
   const datetime lastBarTime = time[rates_total - 1];
   const color    bgColor     = ChartBackgroundColor();

   MqlDateTime lastDay;
   TimeToStruct(lastBarTime, lastDay);
   lastDay.hour = 0;
   lastDay.min  = 0;
   lastDay.sec  = 0;
   const datetime todayStart = StructToTime(lastDay);

   for(int d = 0; d < days; d++)
     {
      const datetime dayStart = todayStart - d * 86400;
      MqlDateTime dayParts;
      TimeToStruct(dayStart, dayParts);
      if(dayParts.day_of_week == 0 || dayParts.day_of_week == 6)
         continue;                                // skip Sunday and Saturday

      DrawOneSession("ASIA", "ASIA", dayStart,
                     ClampHour(InpAsiaStartHour), ClampHour(InpAsiaEndHour), InpAsiaColor,
                     lastBarTime, topPrice, bottomPrice, bgColor, d);
      DrawOneSession("LON", "LONDON", dayStart,
                     ClampHour(InpLondonStartHour), ClampHour(InpLondonEndHour), InpLondonColor,
                     lastBarTime, topPrice, bottomPrice, bgColor, d);
      DrawOneSession("NY", "NEW YORK", dayStart,
                     ClampHour(InpNewYorkStartHour), ClampHour(InpNewYorkEndHour), InpNewYorkColor,
                     lastBarTime, topPrice, bottomPrice, bgColor, d);
     }
  }

//+------------------------------------------------------------------+
//| Full redraw: remove the indicator's own objects, then rebuild    |
//| the levels and the session boxes from the current bars.          |
//+------------------------------------------------------------------+
void RebuildAll(const datetime &time[], const double &high[], const double &low[],
                const double &close[], const int rates_total)
  {
   DeleteOwnObjects();

   const int lookback = ClampInt(InpLookbackBars, 20, rates_total);
   const int first    = rates_total - lookback;
   const int last     = rates_total - 1;

//--- price range of the window, used as the top/bottom of the session boxes
   double topPrice    = high[first];
   double bottomPrice = low[first];
   for(int i = first + 1; i <= last; i++)
     {
      if(high[i] > topPrice)
         topPrice = high[i];
      if(low[i] < bottomPrice)
         bottomPrice = low[i];
     }
   double margin = (topPrice - bottomPrice) * 0.05;
   if(margin <= 0)
      margin = 10 * _Point;
   topPrice    += margin;
   bottomPrice -= margin;

   LevelInfo levels[];
   const int found = FindLevels(high, low, rates_total, close[last], levels);
   if(found > 0)
     {
      const datetime labelTime = time[last] + PeriodSeconds();
      DrawLevels(levels, labelTime);
     }

   if(InpShowSessions)
      DrawSessions(time, rates_total, topPrice, bottomPrice);

   ChartRedraw();
  }

//+------------------------------------------------------------------+
//| Custom indicator initialization function                         |
//+------------------------------------------------------------------+
int OnInit()
  {
   IndicatorSetString(INDICATOR_SHORTNAME, "Support Resistance Sessions");
   g_lastBarTime = 0;
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
//| Custom indicator deinitialization function: remove only the      |
//| objects this indicator created.                                  |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   DeleteOwnObjects();
   ChartRedraw();
  }

//+------------------------------------------------------------------+
//| Custom indicator iteration function. Recalculation runs only     |
//| on the first call and when a new bar appears, so ticks do not    |
//| trigger a rebuild. Changing an input re-initializes the          |
//| indicator, which rebuilds everything with the new settings.      |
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
   if(rates_total < 30)
      return(0);

   const datetime lastBarTime = time[rates_total - 1];
   if(prev_calculated == 0 || lastBarTime != g_lastBarTime)
     {
      RebuildAll(time, high, low, close, rates_total);
      g_lastBarTime = lastBarTime;
     }
   return(rates_total);
  }
//+------------------------------------------------------------------+
