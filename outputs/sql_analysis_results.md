# SQL analysis results (from actual run of sql/02_analysis.sql)

## Q1.1 How big is the business in this data?
_1 rows, 11.5s_

|   customers |   orders |       items |   avg_basket_size |   reorder_rate |
|------------:|---------:|------------:|------------------:|---------------:|
|      206209 |  3346083 | 3.38191e+07 |             10.11 |         0.5901 |

## Q1.2 What share of customers vs share of orders does each segment hold?
_5 rows, 610.2s_

| segment              |   customers |   pct_customers |   orders |   pct_orders |   avg_basket_size |
|:---------------------|------------:|----------------:|---------:|-------------:|------------------:|
| Champions            |       31041 |            15.1 |  1451014 |         43.4 |              9.98 |
| Loyal Regulars       |       45742 |            22.2 |   894464 |         26.7 |             10.43 |
| Stock-Up Shoppers    |       25275 |            12.3 |   215888 |          6.5 |             18.06 |
| Occasional           |       63920 |            31   |   524170 |         15.7 |              8.23 |
| At-Risk / Infrequent |       40231 |            19.5 |   260547 |          7.8 |              6.9  |

## Q1.3 How concentrated are orders across customer deciles?
_10 rows, 5.6s_

|   decile |   customers |   min_orders |   max_orders |           orders |   pct_orders |   cum_pct_orders |
|---------:|------------:|-------------:|-------------:|-----------------:|-------------:|-----------------:|
|        1 |       20621 |           37 |          100 |      1.17643e+06 |         35.2 |             35.2 |
|        2 |       20621 |           24 |           37 | 607490           |         18.2 |             53.3 |
|        3 |       20621 |           17 |           24 | 412808           |         12.3 |             65.7 |
|        4 |       20621 |           13 |           17 | 304488           |          9.1 |             74.8 |
|        5 |       20621 |           10 |           13 | 233507           |          7   |             81.7 |
|        6 |       20621 |            8 |           10 | 183396           |          5.5 |             87.2 |
|        7 |       20621 |            6 |            8 | 146020           |          4.4 |             91.6 |
|        8 |       20621 |            5 |            6 | 115563           |          3.5 |             95   |
|        9 |       20621 |            4 |            5 |  92588           |          2.8 |             97.8 |
|       10 |       20620 |            3 |            4 |  73794           |          2.2 |            100   |

## Q1.4 How does each segment behave compared with the average customer?
_5 rows, 2.0s_

| segment              |   avg_orders |   avg_median_gap_days |   avg_basket |   avg_reorder_ratio |   orders_index_vs_avg |   basket_index_vs_avg |
|:---------------------|-------------:|----------------------:|-------------:|--------------------:|----------------------:|----------------------:|
| Champions            |         46.7 |                   5.4 |         10   |               0.691 |                  2.88 |                  1    |
| Loyal Regulars       |         19.6 |                   9   |         10.3 |               0.572 |                  1.21 |                  1.03 |
| Stock-Up Shoppers    |          8.5 |                  22.4 |         18.1 |               0.467 |                  0.53 |                  1.81 |
| Occasional           |          8.2 |                  12.9 |          8.5 |               0.432 |                  0.51 |                  0.86 |
| At-Risk / Infrequent |          6.5 |                  27.9 |          6.9 |               0.384 |                  0.4  |                  0.69 |

## Q2.1 What % of orders arrives in each hour, and by when is half the day's demand in?
_24 rows, 4.5s_

|   hr |   orders |   pct_orders |   cum_pct_orders |
|-----:|---------:|-------------:|-----------------:|
|    0 |    22224 |         0.66 |              0.7 |
|    1 |    12103 |         0.36 |              1   |
|    2 |     7375 |         0.22 |              1.2 |
|    3 |     5343 |         0.16 |              1.4 |
|    4 |     5393 |         0.16 |              1.6 |
|    5 |     9374 |         0.28 |              1.8 |
|    6 |    29913 |         0.89 |              2.7 |
|    7 |    90032 |         2.69 |              5.4 |
|    8 |   174664 |         5.22 |             10.7 |
|    9 |   252529 |         7.55 |             18.2 |
|   10 |   282470 |         8.44 |             26.6 |
|   11 |   278616 |         8.33 |             35   |
|   12 |   266828 |         7.97 |             42.9 |
|   13 |   271885 |         8.13 |             51.1 |
|   14 |   276659 |         8.27 |             59.3 |
|   15 |   277207 |         8.28 |             67.6 |
|   16 |   266444 |         7.96 |             75.6 |
|   17 |   223433 |         6.68 |             82.3 |
|   18 |   178556 |         5.34 |             87.6 |
|   19 |   137341 |         4.1  |             91.7 |
|   20 |   102087 |         3.05 |             94.8 |
|   21 |    76486 |         2.29 |             97   |
|   22 |    59982 |         1.79 |             98.8 |
|   23 |    39139 |         1.17 |            100   |

## Q2.2 Which 10 day-hour slots are the busiest?
_10 rows, 2.3s_

| day_label   | hour_label   | day_type   |   orders |   pct_orders |   slot_rank |
|:------------|:-------------|:-----------|---------:|-------------:|------------:|
| Day 1       | 10:00        | Weekend*   |    54719 |         1.64 |           1 |
| Day 0       | 14:00        | Weekend*   |    53077 |         1.59 |           2 |
| Day 0       | 15:00        | Weekend*   |    52538 |         1.57 |           3 |
| Day 0       | 13:00        | Weekend*   |    52414 |         1.57 |           4 |
| Day 1       | 09:00        | Weekend*   |    51027 |         1.52 |           5 |
| Day 1       | 11:00        | Weekend*   |    50640 |         1.51 |           6 |
| Day 0       | 12:00        | Weekend*   |    50144 |         1.5  |           7 |
| Day 0       | 11:00        | Weekend*   |    49711 |         1.49 |           8 |
| Day 0       | 16:00        | Weekend*   |    48173 |         1.44 |           9 |
| Day 0       | 10:00        | Weekend*   |    47244 |         1.41 |          10 |

## Q2.3 Do segments shop at different times of day and week?
_5 rows, 58.6s_

| segment              |   orders |   pct_early_morning |   pct_morning |   pct_afternoon |   pct_evening |   pct_night |   pct_weekend |
|:---------------------|---------:|--------------------:|--------------:|----------------:|--------------:|------------:|--------------:|
| Champions            |  1451014 |                10.3 |          25.7 |            39.5 |          17.8 |         6.6 |          33.5 |
| Loyal Regulars       |   894464 |                 8.6 |          23.5 |            41   |          20   |         7   |          35.2 |
| Stock-Up Shoppers    |   215888 |                 7.1 |          22.3 |            43.4 |          20   |         7.3 |          39.6 |
| Occasional           |   524170 |                 7.9 |          23.2 |            41.4 |          20.7 |         6.8 |          35.3 |
| At-Risk / Infrequent |   260547 |                 7.7 |          23.1 |            41.9 |          20.4 |         6.9 |          34.9 |

## Q2.4 How does the hourly demand curve differ between weekend and weekday days?
_48 rows, 6.9s_

| day_type           |   hr |   orders_per_day |   moving_avg_3h |
|:-------------------|-----:|-----------------:|----------------:|
| Weekday (Day 2-6)  |    0 |             2958 |            2277 |
| Weekday (Day 2-6)  |    1 |             1595 |            1845 |
| Weekday (Day 2-6)  |    2 |              982 |            1104 |
| Weekday (Day 2-6)  |    3 |              736 |             827 |
| Weekday (Day 2-6)  |    4 |              764 |             944 |
| Weekday (Day 2-6)  |    5 |             1330 |            2123 |
| Weekday (Day 2-6)  |    6 |             4275 |            5978 |
| Weekday (Day 2-6)  |    7 |            12328 |           13112 |
| Weekday (Day 2-6)  |    8 |            22732 |           22469 |
| Weekday (Day 2-6)  |    9 |            32348 |           30394 |
| Weekday (Day 2-6)  |   10 |            36101 |           34701 |
| Weekday (Day 2-6)  |   11 |            35653 |           35287 |
| Weekday (Day 2-6)  |   12 |            34106 |           34829 |
| Weekday (Day 2-6)  |   13 |            34728 |           34793 |
| Weekday (Day 2-6)  |   14 |            35546 |           35369 |
| Weekday (Day 2-6)  |   15 |            35833 |           35420 |
| Weekday (Day 2-6)  |   16 |            34881 |           33488 |
| Weekday (Day 2-6)  |   17 |            29751 |           29638 |
| Weekday (Day 2-6)  |   18 |            24284 |           24253 |
| Weekday (Day 2-6)  |   19 |            18726 |           18891 |
| Weekday (Day 2-6)  |   20 |            13663 |           14176 |
| Weekday (Day 2-6)  |   21 |            10139 |           10618 |
| Weekday (Day 2-6)  |   22 |             8051 |            7858 |
| Weekday (Day 2-6)  |   23 |             5385 |            6718 |
| Weekend* (Day 0-1) |    0 |             3718 |            2891 |
| Weekend* (Day 0-1) |    1 |             2064 |            2338 |
| Weekend* (Day 0-1) |    2 |             1234 |            1376 |
| Weekend* (Day 0-1) |    3 |              831 |             950 |
| Weekend* (Day 0-1) |    4 |              787 |             993 |
| Weekend* (Day 0-1) |    5 |             1362 |            2139 |
| Weekend* (Day 0-1) |    6 |             4268 |            6608 |
| Weekend* (Day 0-1) |    7 |            14196 |           16322 |
| Weekend* (Day 0-1) |    8 |            30503 |           30031 |
| Weekend* (Day 0-1) |    9 |            45396 |           42293 |
| Weekend* (Day 0-1) |   10 |            50982 |           48851 |
| Weekend* (Day 0-1) |   11 |            50176 |           49769 |
| Weekend* (Day 0-1) |   12 |            48149 |           49149 |
| Weekend* (Day 0-1) |   13 |            49123 |           48912 |
| Weekend* (Day 0-1) |   14 |            49465 |           49203 |
| Weekend* (Day 0-1) |   15 |            49021 |           48169 |
| Weekend* (Day 0-1) |   16 |            46021 |           44127 |
| Weekend* (Day 0-1) |   17 |            37340 |           37309 |
| Weekend* (Day 0-1) |   18 |            28568 |           29255 |
| Weekend* (Day 0-1) |   19 |            21857 |           22437 |
| Weekend* (Day 0-1) |   20 |            16887 |           17213 |
| Weekend* (Day 0-1) |   21 |            12896 |           13215 |
| Weekend* (Day 0-1) |   22 |             9863 |            9622 |
| Weekend* (Day 0-1) |   23 |             6108 |            7985 |

## Q3.1 Which departments carry at least 1% of all items, and how much each?
_15 rows, 0.7s_

| department_label   |   products |            items |   pct_items_of_listed |
|:-------------------|-----------:|-----------------:|----------------------:|
| Produce            |       1684 |      9.88838e+06 |                  29.9 |
| Dairy Eggs         |       3449 |      5.63107e+06 |                  17   |
| Snacks             |       6264 |      3.00641e+06 |                   9.1 |
| Beverages          |       4365 |      2.80418e+06 |                   8.5 |
| Frozen             |       4007 |      2.33686e+06 |                   7.1 |
| Pantry             |       5371 |      1.95682e+06 |                   5.9 |
| Bakery             |       1516 |      1.22518e+06 |                   3.7 |
| Canned Goods       |       2092 |      1.11486e+06 |                   3.4 |
| Deli               |       1322 |      1.09554e+06 |                   3.3 |
| Dry Goods Pasta    |       1858 | 905340           |                   2.7 |
| Household          |       3085 | 774652           |                   2.3 |
| Meat Seafood       |        907 | 739238           |                   2.2 |
| Breakfast          |       1115 | 739069           |                   2.2 |
| Personal Care      |       6563 | 468693           |                   1.4 |
| Babies             |       1081 | 438743           |                   1.3 |

## Q3.2 How few products drive 80% of all items sold (Pareto)?
_1 rows, 1.7s_

|   products_for_80pct_items |   products_sold |   pct_of_products |
|---------------------------:|----------------:|------------------:|
|                       4559 |           49685 |               9.2 |

## Q3.3 How big are baskets?
_6 rows, 6.7s_

| basket_band   |   orders |   pct_orders |   cum_pct_orders |
|:--------------|---------:|-------------:|-----------------:|
| 01-03         |   573014 |         17.1 |             17.1 |
| 04-07         |   932454 |         27.9 |             45   |
| 08-12         |   865482 |         25.9 |             70.9 |
| 13-20         |   657284 |         19.6 |             90.5 |
| 21-30         |   248821 |          7.4 |             97.9 |
| 31+           |    69028 |          2.1 |            100   |

## Q4.1 Which departments have the highest reorder rate (min. 100,000 items)?
_18 rows, 470.8s_

| department_label   |   items |   reordered_items |   reorder_rate |
|:-------------------|--------:|------------------:|---------------:|
| Dairy Eggs         | 5631067 |       3.77372e+06 |          0.67  |
| Beverages          | 2804175 |       1.83295e+06 |          0.654 |
| Produce            | 9888378 |       6.4326e+06  |          0.651 |
| Bakery             | 1225181 |  769880           |          0.628 |
| Deli               | 1095540 |  666231           |          0.608 |
| Pets               |  102221 |   61594           |          0.603 |
| Babies             |  438743 |  253453           |          0.578 |
| Snacks             | 3006412 |       1.72708e+06 |          0.574 |
| Alcohol            |  159294 |   90992           |          0.571 |
| Meat Seafood       |  739238 |  420349           |          0.569 |
| Breakfast          |  739069 |  414877           |          0.561 |
| Frozen             | 2336858 |       1.26806e+06 |          0.543 |
| Dry Goods Pasta    |  905340 |  418466           |          0.462 |
| Canned Goods       | 1114857 |  511317           |          0.459 |
| Household          |  774652 |  312447           |          0.403 |
| International      |  281155 |  103938           |          0.37  |
| Pantry             | 1956819 |  679799           |          0.347 |
| Personal Care      |  468693 |  150855           |          0.322 |

## Q4.2 What are the top 3 products per department by reorder rate (min. 5,000 orders)?
_51 rows, 0.1s_

| department_label   |   rank_in_department | product_name                                                                 |   times_ordered |   reorder_rate |
|:-------------------|---------------------:|:-----------------------------------------------------------------------------|----------------:|---------------:|
| Alcohol            |                    1 | Vodka                                                                        |            5666 |          0.724 |
| Alcohol            |                    2 | Chardonnay                                                                   |            6346 |          0.688 |
| Alcohol            |                    3 | Sauvignon Blanc                                                              |            8541 |          0.685 |
| Babies             |                    1 | Stage 1 Apples Sweet Potatoes Pumpkin & Blueberries Organic Pureed Baby Food |            5727 |          0.703 |
| Babies             |                    2 | Organic Pears, Peas and Broccoli Puree Stage 1                               |            5148 |          0.686 |
| Babies             |                    3 | Organic Mixed Berry Yogurt & Fruit Snack                                     |            5743 |          0.652 |
| Bakery             |                    1 | Organic Honey Sweet Whole Wheat Bread                                        |           12088 |          0.803 |
| Bakery             |                    2 | Authentic French Brioche                                                     |            7843 |          0.752 |
| Bakery             |                    3 | 100% Whole Wheat Bread                                                       |           63114 |          0.738 |
| Beverages          |                    1 | Italian Sparkling Mineral Water                                              |           32069 |          0.814 |
| Beverages          |                    2 | Pure Sparkling Water                                                         |           30009 |          0.813 |
| Beverages          |                    3 | Zero Calorie Cola                                                            |            8905 |          0.813 |
| Breakfast          |                    1 | Ancient Grain Original Granola                                               |            6760 |          0.678 |
| Breakfast          |                    2 | Original Multigrain Spoonfuls Cereal                                         |            5720 |          0.673 |
| Breakfast          |                    3 | Cherrios Honey Nut                                                           |            7773 |          0.656 |
| Bulk               |                    1 | Dried Mango                                                                  |           10596 |          0.746 |
| Bulk               |                    2 | Organic Rolled Oats                                                          |            6639 |          0.639 |
| Canned Goods       |                    1 | Organic AppleApple                                                           |           16780 |          0.718 |
| Canned Goods       |                    2 | Gogo Squeez Organic Apple Strawberry Applesauce on the Go                    |            5680 |          0.685 |
| Canned Goods       |                    3 | Organic Black Beans                                                          |           39577 |          0.59  |
| Dairy Eggs         |                    1 | Whole Organic Omega 3 Milk                                                   |            9410 |          0.86  |
| Dairy Eggs         |                    2 | Organic Lactose Free Whole Milk                                              |            8742 |          0.859 |
| Dairy Eggs         |                    3 | Milk, Organic, Vitamin D                                                     |           20770 |          0.855 |
| Deli               |                    1 | Tuna Salad                                                                   |            6252 |          0.769 |
| Deli               |                    2 | Avocado Roll                                                                 |            6067 |          0.768 |
| Deli               |                    3 | Roasted Turkey                                                               |           10521 |          0.748 |
| Dry Goods Pasta    |                    1 | Marinara Sauce                                                               |           20752 |          0.628 |
| Dry Goods Pasta    |                    2 | Creamy Deluxe Shells & Real Aged Cheddar Sauce                               |            5144 |          0.608 |
| Dry Goods Pasta    |                    3 | All Natural Marinara Sauce                                                   |            8864 |          0.595 |
| Frozen             |                    1 | Air Chilled Breaded Chicken Breast Nuggets                                   |            8878 |          0.73  |
| Frozen             |                    2 | Chicken Breast Tenders Breaded                                               |            8773 |          0.712 |
| Frozen             |                    3 | Macaroni & Cheese                                                            |           18132 |          0.699 |
| Household          |                    1 | Sustainably Soft Bath Tissue                                                 |           19052 |          0.6   |
| Household          |                    2 | 100% Recycled Paper Towels                                                   |           29047 |          0.592 |
| Household          |                    3 | 100% Recycled Bathroom Tissue                                                |            7546 |          0.592 |
| International      |                    1 | Organic Sea Salt Roasted Seaweed Snacks                                      |           10690 |          0.638 |
| International      |                    2 | Taco Seasoning                                                               |            9397 |          0.54  |
| Meat Seafood       |                    1 | Ground Buffalo                                                               |            5922 |          0.717 |
| Meat Seafood       |                    2 | Uncured, No Sugar, Hickory Smoked Bacon                                      |            5076 |          0.691 |
| Meat Seafood       |                    3 | Natural Chicken & Sage Breakfast Sausage                                     |           15131 |          0.676 |
| Pantry             |                    1 | Cinnamon Rolls with Icing                                                    |           12561 |          0.595 |
| Pantry             |                    2 | Cucumber & Garlic  Tzatziki                                                  |            7498 |          0.582 |
| Pantry             |                    3 | Sliced Black Olives                                                          |           11225 |          0.58  |
| Personal Care      |                    1 | Lavender Hand Soap                                                           |            6199 |          0.334 |
| Personal Care      |                    2 | Lemon Verbena Hand Soap                                                      |            5142 |          0.306 |
| Produce            |                    1 | Banana                                                                       |          491291 |          0.845 |
| Produce            |                    2 | Bag of Organic Bananas                                                       |          394930 |          0.834 |
| Produce            |                    3 | Organic Hass Avocado                                                         |          220877 |          0.798 |
| Snacks             |                    1 | Extra Fancy Unsalted Mixed Nuts                                              |           10030 |          0.818 |
| Snacks             |                    2 | Trail Mix                                                                    |           12601 |          0.783 |
| Snacks             |                    3 | Milk Chocolate Almonds                                                       |            5278 |          0.768 |

## Q4.3 How does the share of reordered items change as customers place more orders?
_8 rows, 12.4s_

| order_number_band   |   orders |   reorder_rate |   avg_basket |
|:--------------------|---------:|---------------:|-------------:|
| 001                 |   206209 |          0     |        10.08 |
| 002                 |   206209 |          0.272 |         9.93 |
| 003                 |   206209 |          0.386 |         9.94 |
| 004-005             |   372595 |          0.477 |         9.99 |
| 006-010             |   651189 |          0.588 |        10.1  |
| 011-020             |   727252 |          0.692 |        10.17 |
| 021-050             |   763501 |          0.778 |        10.32 |
| 051-100             |   212919 |          0.83  |         9.69 |

## Q4.4 Do customers' gaps between orders shorten or lengthen over time (LAG)?
_5 rows, 107.3s_

| order_number_band   |   orders |   avg_gap_days |   pct_gap_30plus |   pct_shorter_than_previous |   pct_longer_than_previous |
|:--------------------|---------:|---------------:|-----------------:|----------------------------:|---------------------------:|
| 02-03               |   412418 |           15.3 |             23   |                        42.1 |                       42.7 |
| 04-05               |   372595 |           14.9 |             21.5 |                        42.2 |                       43.5 |
| 06-10               |   651189 |           13.2 |             15.2 |                        43.5 |                       45   |
| 11-20               |   727252 |           10.5 |              7.6 |                        44.2 |                       45.7 |
| 21+                 |   976420 |            6.5 |              1.7 |                        43.1 |                       44.2 |

## Q4.5 Are items added to the cart first more likely to be reorders?
_6 rows, 340.7s_

| cart_position_band   |   items |   reorder_rate |
|:---------------------|--------:|---------------:|
| 01                   | 3346083 |          0.679 |
| 02                   | 3182490 |          0.677 |
| 03-05                | 8303968 |          0.639 |
| 06-10                | 9282274 |          0.577 |
| 11-20                | 7450670 |          0.516 |
| 21+                  | 2253621 |          0.452 |

## Q4.6 Which high-volume products have the strongest repeat buying (habit products)?
_10 rows, 0.3s_

|   volume_rank | product_name           | department_label   |   times_ordered |   repeat_customer_share |   reorder_rate |   habit_products |   habit_share_of_items |
|--------------:|:-----------------------|:-------------------|----------------:|------------------------:|---------------:|-----------------:|-----------------------:|
|             1 | Banana                 | Produce            |          491291 |                   0.751 |          0.845 |             5446 |                   0.68 |
|             2 | Bag of Organic Bananas | Produce            |          394930 |                   0.717 |          0.834 |             5446 |                   0.68 |
|             3 | Organic Strawberries   | Produce            |          275577 |                   0.652 |          0.778 |             5446 |                   0.68 |
|             4 | Organic Baby Spinach   | Produce            |          251705 |                   0.671 |          0.774 |             5446 |                   0.68 |
|             5 | Organic Hass Avocado   | Produce            |          220877 |                   0.672 |          0.798 |             5446 |                   0.68 |
|             6 | Organic Avocado        | Produce            |          184224 |                   0.648 |          0.761 |             5446 |                   0.68 |
|             7 | Large Lemon            | Produce            |          160792 |                   0.591 |          0.698 |             5446 |                   0.68 |
|             8 | Strawberries           | Produce            |          149445 |                   0.571 |          0.7   |             5446 |                   0.68 |
|             9 | Limes                  | Produce            |          146660 |                   0.562 |          0.682 |             5446 |                   0.68 |
|            10 | Organic Whole Milk     | Dairy Eggs         |          142813 |                   0.669 |          0.831 |             5446 |                   0.68 |

## Q5.1 Which cross-department product pairs are bought together far more than chance?
_10 rows, 0.0s_

| product_a                          | department_a   | product_b                       | department_b   |   orders_together |   lift |   confidence_a_to_b |   confidence_b_to_a |
|:-----------------------------------|:---------------|:--------------------------------|:---------------|------------------:|-------:|--------------------:|--------------------:|
| Original Potato Chips              | Snacks         | French Onion Dip                | Deli           |               566 |  129.3 |               0.137 |               0.16  |
| Hot Dog Buns                       | Bakery         | Beef Franks                     | Meat Seafood   |               988 |   69   |               0.139 |               0.146 |
| Scoops! Tortilla Chips             | Snacks         | Salsa Con Queso Medium          | Pantry         |               524 |   65.2 |               0.065 |               0.156 |
| Crunchy Oats 'n Honey Granola Bars | Snacks         | Nutri Grain Bars Multi Pack     | Breakfast      |               655 |   65.2 |               0.072 |               0.177 |
| Thick & Crispy Tortilla Chips      | Snacks         | Medium Salsa Roja               | Deli           |               735 |   49   |               0.094 |               0.115 |
| Roasted Pine Nut Hummus            | Deli           | Organic Simply Naked Pita Chips | Snacks         |              1545 |   46.3 |               0.13  |               0.165 |
| Mixed Fruit Fruit Snacks           | Snacks         | Nutri Grain Bars Multi Pack     | Breakfast      |               529 |   45.8 |               0.051 |               0.143 |
| Eggo Homestyle Waffles             | Frozen         | Original Syrup                  | Pantry         |               528 |   45.3 |               0.056 |               0.127 |
| Thin & Light Tortilla Chips        | Snacks         | Medium Salsa Roja               | Deli           |               642 |   44   |               0.084 |               0.1   |
| Thick & Crispy Tortilla Chips      | Snacks         | Mild Salsa Roja                 | Deli           |               533 |   43.6 |               0.068 |               0.102 |

## Q5.2 For our 5 best-selling products, what is the most likely add-on?
_5 rows, 0.7s_

| best_seller            | most_likely_add_on     |   orders_together |   confidence |   lift |
|:-----------------------|:-----------------------|------------------:|-------------:|-------:|
| Banana                 | Organic Strawberries   |             58330 |        0.119 |   1.44 |
| Bag of Organic Bananas | Organic Hass Avocado   |             64761 |        0.164 |   2.48 |
| Organic Strawberries   | Bag of Organic Bananas |             64702 |        0.235 |   1.99 |
| Organic Baby Spinach   | Banana                 |             53395 |        0.212 |   1.44 |
| Organic Hass Avocado   | Bag of Organic Bananas |             64761 |        0.293 |   2.48 |

## Q6.1 Which segments show a "slowing down" signal in their most recent order (LEAD)?
_5 rows, 104.6s_

| segment              |   customers |   avg_latest_gap_days |   customers_latest_gap_30plus |   pct_latest_gap_30plus |
|:---------------------|------------:|----------------------:|------------------------------:|------------------------:|
| Champions            |       31041 |                   8.2 |                          1778 |                     5.7 |
| Loyal Regulars       |       45742 |                  13.4 |                          7032 |                    15.4 |
| Stock-Up Shoppers    |       25275 |                  22.1 |                         11255 |                    44.5 |
| Occasional           |       63920 |                  15.7 |                         14152 |                    22.1 |
| At-Risk / Infrequent |       40231 |                  25.2 |                         25167 |                    62.6 |
