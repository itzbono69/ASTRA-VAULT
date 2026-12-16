"""English -> Arabic translations for ASTRA VAULT. Templates call _('English text'); flashes go through tr()."""
import re
from flask import g, has_request_context

AR = {
    # navigation / general
    "Store": "المتجر", "About": "من نحن", "Cart": "السلة", "My orders": "طلباتي", "My tickets": "تذاكري",
    "Notifications": "الإشعارات", "Warnings": "التحذيرات", "My warnings": "تحذيراتي", "Admin panel": "لوحة الإدارة",
    "Support desk": "مكتب الدعم", "Staff panel": "لوحة الفريق", "Log out": "تسجيل الخروج", "Log in": "تسجيل الدخول",
    "Sign up": "حساب جديد", "Menu": "القائمة", "Shop": "تسوّق", "Help": "مساعدة", "Track an order": "تتبّع طلب",
    "Open a ticket": "افتح تذكرة", "FAQ": "الأسئلة الشائعة", "All rights reserved.": "جميع الحقوق محفوظة.",
    "Powering your digital world.": "نُشغّل عالمك الرقمي.",
    "ASTRA VAULT — your Discord store for games, subscriptions, Discord products and digital items.":
        "بيكسل كور — متجرك على ديسكورد للألعاب والاشتراكات ومنتجات ديسكورد والمنتجات الرقمية.",
    "EGP": "ج.م", "USD": "دولار", "SAR": "ر.س", "AED": "د.إ",
    # home
    "Your Digital Hub": "وجهتك الرقمية",
    "Games, subscriptions, Discord products and digital items. Order in a few clicks, and our team delivers it to you on Discord.":
        "ألعاب واشتراكات ومنتجات ديسكورد ومنتجات رقمية. اطلب بنقرات قليلة، وفريقنا يسلّمها لك على ديسكورد.",
    "Browse the store": "تصفّح المتجر", "Pick and order": "اختر واطلب",
    "Choose a game, subscription or digital item, then send your Discord username.":
        "اختر لعبة أو اشتراكًا أو منتجًا رقميًا، ثم أرسل اسم مستخدمك في ديسكورد.",
    "Track every step": "تابع كل خطوة",
    "Follow your order from Pending to Delivered, with a notification at every change.":
        "تابع طلبك من «قيد المراجعة» حتى «تم التسليم»، مع إشعار عند كل تغيير.",
    "Real support": "دعم حقيقي",
    "Open a ticket and let us take care of the rest. A real team answers it.":
        "افتح تذكرة ودعنا نتولّى الباقي. فريق حقيقي يرد عليك.",
    "Delivered on Discord": "التسليم على ديسكورد",
    "We deliver straight to your Discord account. No extra apps needed.":
        "نسلّم مباشرة إلى حسابك على ديسكورد. بدون أي تطبيقات إضافية.",
    "The store": "المتجر", "Search the store": "ابحث في المتجر", "Search": "بحث", "All": "الكل",
    "Sold out": "نفد", "left": "متبقي", "Available": "متاح", "No results for": "لا توجد نتائج لـ",
    "Nothing here yet. New listings will show up as soon as the team adds them.":
        "لا يوجد شيء هنا بعد. ستظهر المنتجات الجديدة بمجرد أن يضيفها الفريق.",
    "Need help with an order?": "تحتاج مساعدة في طلب؟",
    "Open a ticket and let us take care of the rest.": "افتح تذكرة ودعنا نتولّى الباقي.",
    # about
    "ASTRA VAULT is a Discord store for games, subscriptions, Discord products and digital items. This website is where you order, follow your order, and get help from our team.":
        "بيكسل كور متجر على ديسكورد للألعاب والاشتراكات ومنتجات ديسكورد والمنتجات الرقمية. من هذا الموقع تطلب وتتابع طلبك وتحصل على مساعدة فريقنا.",
    "Games": "ألعاب", "Subscriptions": "اشتراكات", "Discord Products": "منتجات ديسكورد", "Digital Items": "منتجات رقمية",
    "Game keys and game-related items.": "مفاتيح ألعاب ومنتجات متعلقة بالألعاب.",
    "Subscriptions you can order directly with your Discord username.": "اشتراكات تطلبها مباشرة باسم مستخدمك في ديسكورد.",
    "Products and services for your Discord server or account.": "منتجات وخدمات لسيرفرك أو حسابك على ديسكورد.",
    "Other digital items delivered to you on Discord.": "منتجات رقمية أخرى تصلك على ديسكورد.",
    "How it works": "كيف يعمل", "Choose": "اختر", "Order": "اطلب", "Get it on Discord": "استلمه على ديسكورد",
    "Pick a listing. Items with limited stock go to your cart, unlimited ones are ordered directly from their page.":
        "اختر منتجًا. المنتجات محدودة الكمية تذهب إلى السلة، وغير المحدودة تُطلب مباشرة من صفحتها.",
    "Send your Discord username and any details we ask for. Your order starts as Pending.":
        "أرسل اسم مستخدمك في ديسكورد وأي تفاصيل نطلبها. يبدأ طلبك بحالة «قيد المراجعة».",
    "Our team confirms your order with you on Discord and delivers it. Every status change reaches you as a notification.":
        "يؤكد فريقنا طلبك معك على ديسكورد ويسلّمه. كل تغيير في الحالة يصلك كإشعار.",
    "Do I need an account?": "هل أحتاج إلى حساب؟",
    "Yes. An account lets you track your orders, get notifications and open tickets.":
        "نعم. الحساب يتيح لك تتبّع طلباتك واستلام الإشعارات وفتح التذاكر.",
    "How will I receive my order?": "كيف أستلم طلبي؟",
    "On Discord. Our team contacts you using the username you entered, so double-check it before you order.":
        "على ديسكورد. يتواصل معك فريقنا عبر اسم المستخدم الذي كتبته، فتأكد منه قبل الطلب.",
    "Can I cancel an order?": "هل يمكنني إلغاء طلب؟",
    "Yes, while it is still Pending, from My orders. After it is confirmed, open a ticket and we will help.":
        "نعم، طالما أنه «قيد المراجعة»، من صفحة طلباتي. بعد التأكيد افتح تذكرة وسنساعدك.",
    "How do I get help?": "كيف أحصل على مساعدة؟",
    "Open a ticket from My tickets. A team member replies and you get a notification.":
        "افتح تذكرة من صفحة تذاكري. سيردّ أحد الفريق وستصلك إشعارًا.",
    "Which languages does the site support?": "ما اللغات التي يدعمها الموقع؟",
    "English and Arabic. Switch language from the top bar.": "الإنجليزية والعربية. بدّل اللغة من الشريط العلوي.",
    "Ready to level up?": "جاهز للترقية؟",
    # product / cart
    "Order this now": "اطلب الآن",
    "We will contact you on Discord, so make sure your username is right.": "سنتواصل معك على ديسكورد، فتأكد من صحة اسم المستخدم.",
    "Place order": "تأكيد الطلب", "Please": "من فضلك", "log in": "سجّل الدخول", "or": "أو", "create an account": "أنشئ حسابًا",
    "to order this.": "لتتمكن من الطلب.", "in stock": "في المخزن", "Quantity": "الكمية", "Add to cart": "أضف للسلة",
    "This item is sold out": "هذا المنتج نفد من المخزن", "Your cart": "سلتك", "Item": "المنتج", "Price": "السعر", "Qty": "الكمية",
    "Total": "الإجمالي", "Remove": "حذف", "Update quantities": "تحديث الكميات", "Your details": "بياناتك",
    "We confirm the order and payment details with you on Discord.": "نؤكد الطلب وتفاصيل الدفع معك على ديسكورد.",
    "Please log in to place your order.": "سجّل الدخول لتأكيد طلبك.", 
    "your cart will be kept.": "وسيبقى محتوى سلتك محفوظًا.", "Your cart is empty.": "سلتك فارغة.", "Keep shopping": "واصل التسوق",
    # auth
    "Email": "البريد الإلكتروني", "Password": "كلمة المرور", "No account yet?": "ليس لديك حساب؟",
    "Create an account": "إنشاء حساب", "Name": "الاسم", "Password (at least 8 characters)": "كلمة المرور (٨ أحرف على الأقل)",
    "Confirm password": "تأكيد كلمة المرور", "Create account": "إنشاء الحساب",
    # orders
    "Date": "التاريخ", "Status": "الحالة", "Track order": "تتبّع الطلب", "You have no orders yet.": "ليس لديك طلبات بعد.",
    "Start shopping": "ابدأ التسوق", "This order was cancelled": "تم إلغاء هذا الطلب", "All my orders": "كل طلباتي", "Items": "المنتجات",
    "Open a ticket about this order": "افتح تذكرة عن هذا الطلب", "Order this again": "اطلبه مرة أخرى", "Cancel this order?": "إلغاء هذا الطلب؟",
    "Cancel order": "إلغاء الطلب",
    # tickets
    "New ticket": "تذكرة جديدة", "Subject": "الموضوع", "Last update": "آخر تحديث", "Open": "مفتوحة", "Closed": "مقفولة",
    "No tickets yet. If something is wrong with an order, open a ticket and we will get back to you.":
        "لا توجد تذاكر بعد. إن كانت هناك مشكلة في طلب، افتح تذكرة وسنرد عليك.",
    "Related order (optional)": "طلب مرتبط (اختياري)", "None": "بدون", "Details": "التفاصيل", "Send ticket": "إرسال التذكرة",
    "Ticket": "تذكرة", "Back to list": "رجوع للقائمة", "Customer": "العميل", "View": "عرض", "Close ticket": "قفل التذكرة",
    "Reopen": "إعادة فتح", "Your reply": "ردك", "Send": "إرسال",
    
    "Activity log": "سجل النشاط", "When": "متى", "Who": "من", "Action": "الإجراء", "No log entries yet.": "لا توجد سجلات بعد.",
    "Mark all as read": "تعليم الكل كمقروء", "No notifications yet.": "لا توجد إشعارات بعد.", "From": "من", "Reason": "السبب",
    "You have no warnings. Keep it up!": "ليس لديك تحذيرات. واصل هكذا!", "Support": "الدعم",
    # staff
    "Support tickets": "تذاكر الدعم", "Customer tickets": "تذاكر العملاء", "No tickets here.": "لا توجد تذاكر هنا.", "Needs reply": "تحتاج ردًا",
    "Dashboard": "لوحة التحكم", "Pending orders": "طلبات قيد المراجعة", "Open tickets": "تذاكر مفتوحة", "Total orders": "إجمالي الطلبات",
    "Live listings": "منتجات معروضة", "Users": "المستخدمون", "Sales": "المبيعات", "Recent orders": "آخر الطلبات", "No orders yet.": "لا توجد طلبات بعد.",
    "Listings": "المنتجات", "Orders": "الطلبات", "Tickets": "التذاكر", "Team performance": "أداء الفريق", "Ticket logs": "سجلات التذاكر",
    "Categories": "الأقسام", "Customer info": "بيانات العميل", "Ranks": "الرتب",
    "Products and subscriptions": "المنتجات والاشتراكات", "New listing": "منتج جديد", "Category": "القسم", "Type": "النوع",
    "Unlimited": "غير محدود", "Limited stock": "كمية محدودة", "Stock": "المخزون", "Visibility": "الظهور", "Live": "معروض", "Hidden": "مخفي",
    "Edit": "تعديل", "Hide": "إخفاء", "Show": "إظهار", "Delete": "حذف", "Nothing listed yet.": "لا يوجد شيء معروض بعد.",
    "Delete this listing from the store? This cannot be undone.": "حذف هذا المنتج من المتجر؟ لا يمكن التراجع.",
    "Edit listing": "تعديل المنتج", "Limited stock (goes through the cart)": "كمية محدودة (يمر عبر السلة)",
    "Unlimited (ordered directly from its page)": "غير محدود (يُطلب مباشرة من صفحته)", "optional": "اختياري", "Description": "الوصف",
    "Only the Vault Master can change prices.": "فقط فولت ماستر يمكنه تغيير الأسعار.", "Remove current image": "حذف الصورة الحالية",
    "Image": "الصورة", "Or an image URL": "أو رابط صورة", "Visible in the store": "ظاهر في المتجر", "Save": "حفظ", "Cancel": "إلغاء",
    "No orders with this status.": "لا توجد طلبات بهذه الحالة.", "All orders": "كل الطلبات",
    "Reactivate order as": "إعادة تفعيل الطلب بحالة", "Update status": "تحديث الحالة",
    "The customer is notified of every status change. Cancelling returns limited stock.":
        "يصل العميل إشعار عند كل تغيير في الحالة. الإلغاء يرجّع الكمية المحدودة للمخزن.",
    "Edit order details": "تعديل بيانات الطلب", "Save details": "حفظ البيانات", "Message customer": "راسل العميل", "Related tickets": "تذاكر مرتبطة",
    "open": "مفتوحة", "closed": "مقفولة", "None.": "لا يوجد.", "Message": "رسالة", "Message to": "رسالة إلى",
    "It will appear under My tickets for the customer, and they can reply.": "ستظهر للعميل في «تذاكري» ويمكنه الرد عليها.",
    "Ticket activity log": "سجل نشاط التذاكر", "Ticket number (optional)": "رقم التذكرة (اختياري)", "Ticket number": "رقم التذكرة", "Filter": "تصفية",
    "Showing the latest 300 events.": "عرض آخر ٣٠٠ حدث.", "No activity yet.": "لا يوجد نشاط بعد.",
    "User": "المستخدم", "Rank": "الرتبة", "Manage": "إدارة", "Banned": "محظور", "warning(s)": "تحذير",
    "Set rank": "تعيين الرتبة", "Extra permissions": "صلاحيات إضافية", "Save permissions": "حفظ الصلاحيات", "Give a warning": "إعطاء تحذير",
    "Warn": "تحذير", "Ban reason (optional)": "سبب الحظر (اختياري)", "Ban user": "حظر المستخدم", "Unban": "إلغاء الحظر",
    "Reason:": "السبب:", "Ban this user? They will not be able to log in.": "حظر هذا المستخدم؟ لن يتمكن من تسجيل الدخول.",
    "Name or email": "الاسم أو البريد",
    "Replies, closed tickets and order updates of your support team. Give a warning when something is wrong.":
        "ردود فريق الدعم والتذاكر المقفولة وتحديثات الطلبات. أعطِ تحذيرًا عند وجود خلل.",
    "Member": "العضو", "Replies (7 days / all)": "الردود (٧ أيام / الكل)", "Tickets closed": "تذاكر مقفولة",
    "Order updates (7 days / all)": "تحديثات الطلبات (٧ أيام / الكل)", "Last active": "آخر نشاط", "Send warning": "إرسال التحذير",
    "No team members to show yet. Promote customers to Call center from the Users page.":
        "لا يوجد أعضاء فريق بعد. رقّ عملاء إلى كول سنتر من صفحة المستخدمين.",
    "Name (English)": "الاسم (إنجليزي)", "Name (Arabic)": "الاسم (عربي)", "Add category": "إضافة قسم", "Visible": "ظاهر",
    "Delete this category?": "حذف هذا القسم؟", "Info required from customers": "البيانات المطلوبة من العملاء",
    "These fields are asked when a customer places an order. The Discord username is always required.":
        "تُطلب هذه الحقول عندما يؤكد العميل طلبه. اسم المستخدم في ديسكورد مطلوب دائمًا.",
    "Field name (English)": "اسم الحقل (إنجليزي)", "Field name (Arabic)": "اسم الحقل (عربي)", "Short text": "نص قصير", "Long text": "نص طويل",
    "Required": "مطلوب", "Add field": "إضافة حقل", "Shown": "ظاهر", "Delete this field?": "حذف هذا الحقل؟", "Required by the store": "مطلوب من المتجر",
    "Custom ranks": "رتب مخصصة",
    "Create ranks with exactly the permissions you choose, then assign them to people from the Users page.":
        "أنشئ رتبًا بالصلاحيات التي تختارها، ثم أسندها للأشخاص من صفحة المستخدمين.",
    "Edit rank": "تعديل الرتبة", "New rank": "رتبة جديدة", "Permissions": "الصلاحيات", "Save rank": "حفظ الرتبة", "Members": "الأعضاء",
    "Delete this rank? Its members become customers again.": "حذف هذه الرتبة؟ سيعود أعضاؤها عملاء.", "No custom ranks yet.": "لا توجد رتب مخصصة بعد.",
    "Edit the info required from customers": "تعديل البيانات المطلوبة من العملاء",
    # rank names / statuses / permissions / log labels
    "Customer": "عميل", "Admin": "أدمن", "Call center": "كول سنتر", "Vault Master": "فولت ماستر",
    "Pending": "قيد المراجعة", "Confirmed": "تم التأكيد", "Delivered": "تم التسليم", "Cancelled": "ملغي",
    "Reply to tickets": "الرد على التذاكر", "View orders": "عرض الطلبات", "Update order status and details": "تحديث حالة الطلب وبياناته",
    "Add and edit listings": "إضافة المنتجات وتعديلها", "Change prices": "تغيير الأسعار", "Delete listings": "حذف المنتجات",
    "View customers and message them": "عرض العملاء ومراسلتهم", "Ban and unban users": "حظر المستخدمين وإلغاء الحظر",
    "Manage categories": "إدارة الأقسام", "Edit the info required from customers": "تعديل البيانات المطلوبة من العملاء", 
    "Ticket opened": "فتح تذكرة", "Message sent": "إرسال رسالة", "Ticket closed": "قفل تذكرة", "Ticket reopened": "إعادة فتح تذكرة",
    # errors
    "No access": "لا يوجد صلاحية", "Your rank doesn't have permission to open this page.": "رتبتك لا تملك صلاحية فتح هذه الصفحة.",
    "Page not found": "الصفحة غير موجودة", "The page you're looking for doesn't exist or was removed.": "الصفحة التي تبحث عنها غير موجودة أو تم حذفها.",
    "Request expired": "انتهت صلاحية الطلب", "Something went wrong": "حدث خطأ ما",
    "Something went wrong on our side. Please try again in a moment.": "حدث خطأ من جهتنا. حاول مرة أخرى بعد قليل.",
    "Your session expired or the form was invalid. Go back, refresh the page and try again.":
        "انتهت جلستك أو كان النموذج غير صالح. ارجع وحدّث الصفحة وحاول مرة أخرى.",
    "File is too large (images are limited to 5 MB).": "حجم الملف كبير (الحد الأقصى للصور ٥ ميجا).", "Back to the store": "العودة للمتجر",
    # flashes
    "Enter your name and a valid email.": "اكتب اسمك وبريدًا إلكترونيًا صحيحًا.", "Password must be at least 8 characters.": "كلمة المرور يجب ألا تقل عن ٨ أحرف.",
    "Passwords do not match.": "كلمتا المرور غير متطابقتين.", "This email is already registered.": "هذا البريد مسجل من قبل.",
    "Your account has been created.": "تم إنشاء حسابك.", "This account has been banned.": "تم حظر هذا الحساب.",
    "Your account has been banned.": "تم حظر حسابك.", "Wrong email or password.": "البريد الإلكتروني أو كلمة المرور غير صحيحة.",
    "Enter a valid Discord username (for example: astra_user).": "اكتب اسم مستخدم صحيح في ديسكورد (مثال: astra_user).",
    "Please fill in: {name}": "من فضلك املأ: {name}", "Added to cart.": "تمت الإضافة للسلة.", "This item is sold out.": "هذا المنتج نفد من المخزن.",
    "This listing is ordered directly from its page, not through the cart.": "هذا المنتج يُطلب مباشرة من صفحته وليس عبر السلة.",
    "Your cart is empty.": "سلتك فارغة.", "Not enough stock for “{name}”. Please review your cart.": "الكمية المطلوبة من «{name}» لم تعد متاحة. راجع السلة.",
    "Order placed. Our team will deliver it to you on Discord.": "تم تسجيل طلبك. سيسلّمه لك فريقنا على ديسكورد.",
    "Order placed. Our team will contact you on Discord.": "تم تسجيل طلبك. سيتواصل معك فريقنا على ديسكورد.",
    "Currently unavailable: {items}": "غير متاح حاليًا: {items}",
    "Order items were added to your cart. Review the details and confirm.": "أُضيفت منتجات الطلب إلى سلتك. راجع البيانات وأكّد.",
    "You can't cancel an order once it is confirmed. Open a ticket and we'll help.": "لا يمكن إلغاء الطلب بعد تأكيده. افتح تذكرة وسنساعدك.",
    "Order cancelled.": "تم إلغاء الطلب.", "Enter a subject and describe your problem.": "اكتب عنوانًا واشرح مشكلتك.",
    "Your ticket is open. Our support team will reply soon.": "تم فتح تذكرتك. سيردّ عليك فريق الدعم قريبًا.",
    "This ticket is closed. Reopen it to write a reply.": "هذه التذكرة مقفولة. أعد فتحها لكتابة رد.", "Write a reply.": "اكتب الرد.",
    "This ticket is closed. Only an Admin can reopen it.": "هذه التذكرة مقفولة. الأدمن فقط يقدر يعيد فتحها.",
    "Only an Admin can reopen a ticket.": "الأدمن فقط يقدر يعيد فتح التذكرة.",
    "Ticket #{id} was deleted.": "تم حذف التذكرة #{id}.",
    "Delete ticket": "حذف التذكرة",
    "Delete this ticket and its whole conversation? This cannot be undone.": "حذف التذكرة وكل المحادثة اللي فيها؟ مش هتقدر ترجّعها.",
    "Live chat": "شات مباشر", "Live": "مباشر", "Type a message…": "اكتب رسالتك…",
    "Enter to send · Shift+Enter for a new line": "Enter للإرسال · Shift+Enter لسطر جديد",
    "Enter a subject and a message.": "اكتب العنوان والرسالة.",
    "That file is not a supported image (png / jpg / gif / webp).": "هذا الملف ليس صورة مدعومة (png / jpg / gif / webp).",
    "Enter a name and choose a category.": "اكتب اسمًا واختر قسمًا.", "Price and stock must be numbers.": "السعر والمخزون يجب أن يكونا أرقامًا.",
    "Image URL must start with http:// or https://": "رابط الصورة يجب أن يبدأ بـ http:// أو https://",
    "Listing added to the store.": "تمت إضافة المنتج للمتجر.", "Changes saved.": "تم حفظ التعديلات.",
    "“{name}” was removed from the store. It stays visible inside past orders.": "تمت إزالة «{name}» من المتجر، وسيبقى ظاهرًا داخل الطلبات السابقة.",
    "“{name}” was deleted.": "تم حذف «{name}».",
    "Can't reactivate the order: not enough stock for “{name}”.": "لا يمكن إعادة تفعيل الطلب: المخزون غير كافٍ من «{name}».",
    "Order reactivated. Status is now: {status}": "تمت إعادة تفعيل الطلب وأصبحت حالته: {status}", "Status changed to: {status}": "أصبحت الحالة: {status}",
    "Order details saved.": "تم حفظ بيانات الطلب.", "You can't change your own rank.": "لا يمكنك تغيير رتبة حسابك أنت.",
    "Rank changed to: {role}": "أصبحت الرتبة: {role}", "Permissions saved for {name}.": "تم حفظ صلاحيات {name}.",
    "You can't ban your own account.": "لا يمكنك حظر حسابك أنت.", "You can only ban users ranked below you.": "يمكنك فقط حظر المستخدمين الأقل منك رتبة.",
    "{name} was unbanned.": "تم إلغاء حظر {name}.", "{name} was banned and can no longer log in.": "تم حظر {name} ولن يتمكن من تسجيل الدخول.",
    "Write the reason for the warning.": "اكتب سبب التحذير.", "Warning sent to {name}.": "تم إرسال تحذير إلى {name}.", "Warning removed.": "تم حذف التحذير.",
    "Enter the category name (English).": "اكتب اسم القسم (بالإنجليزية).", "Category added.": "تمت إضافة القسم.", "Category saved.": "تم حفظ القسم.",
    "Category deleted.": "تم حذف القسم.", "This category still has listings. Move or delete them first, or hide the category.":
        "لا يزال في هذا القسم منتجات. انقلها أو احذفها أولًا، أو أخفِ القسم.",
    "Enter the field name (English).": "اكتب اسم الحقل (بالإنجليزية).", "Field added.": "تمت إضافة الحقل.", "Field saved.": "تم حفظ الحقل.",
    "Field deleted.": "تم حذف الحقل.", "This field is required by the store and can't be deleted.": "هذا الحقل مطلوب من المتجر ولا يمكن حذفه.",
    "Enter the rank name (English).": "اكتب اسم الرتبة (بالإنجليزية).", "Rank created. Assign it to people from the Users page.":
        "تم إنشاء الرتبة. أسندها للأشخاص من صفحة المستخدمين.", "Rank saved.": "تم حفظ الرتبة.", "Rank deleted. Its members are customers again.":
        "تم حذف الرتبة. عاد أعضاؤها عملاء.",
}

_ST = {"Pending": "قيد المراجعة", "Confirmed": "تم التأكيد", "Delivered": "تم التسليم", "Cancelled": "ملغي"}
_VERB = {"closed": "أغلق", "reopened": "أعاد فتح"}
_SUPPORT_VERB = {"closed": "بإغلاق", "reopened": "بإعادة فتح"}
# notification / log texts are stored in English; these patterns translate them when displayed
DYN = [
    (r"New ticket #(\d+) from (.+?): (.+)", lambda m: f"تذكرة جديدة #{m[1]} من {m[2]}: {m[3]}"),
    (r"Support replied on your ticket #(\d+): (.+)", lambda m: f"ردّ فريق الدعم على تذكرتك #{m[1]}: {m[2]}"),
    (r"Support (closed|reopened) your ticket #(\d+): (.+)", lambda m: f"قام فريق الدعم {_SUPPORT_VERB[m[1]]} تذكرتك #{m[2]}: {m[3]}"),
    (r"(.+?) replied on ticket #(\d+): (.+)", lambda m: f"{m[1]} ردّ على التذكرة #{m[2]}: {m[3]}"),
    (r"(.+?) (closed|reopened) ticket #(\d+): (.+)", lambda m: f"{m[1]} {_VERB[m[2]]} التذكرة #{m[3]}: {m[4]}"),
    (r"New message from support: (.+)", lambda m: f"رسالة جديدة من الدعم: {m[1]}"),
    (r"New order #(\d+) from (.+)", lambda m: f"طلب جديد #{m[1]} من {m[2]}"),
    (r"Your order #(\d+) is now: (.+)", lambda m: f"أصبح طلبك #{m[1]}: {_ST.get(m[2], m[2])}"),
    (r"You received a warning: (.+)", lambda m: f"وصلك تحذير: {m[1]}"),
    (r"Started by (.+?): (.+)", lambda m: f"بدأها {m[1]}: {m[2]}"),
]
_DYN = [(re.compile(p, re.S), f) for p, f in DYN]


def current_lang():
    return g.get("lang", "en") if has_request_context() else "en"


def tr(s, **kw):
    out = AR.get(s, s) if current_lang() == "ar" else s
    return out.format(**kw) if kw else out


def tr_dyn(text):
    """Translate stored English notification/log text for display."""
    if current_lang() != "ar" or not text:
        return text
    for rx, fn in _DYN:
        m = rx.fullmatch(text)
        if m:
            return fn(m)
    return text
