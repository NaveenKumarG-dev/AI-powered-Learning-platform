"""
Management command to seed the database with individual sub-topics
Usage: python manage.py seed_courses [--clear]

This creates a platform focused on teaching individual sub-topics rather than full courses.
When users search for broad topics like "AI & ML", they'll be shown individual sub-topics to learn.
"""

from django.core.management.base import BaseCommand
from api.models import Course
from api.services.concept_service import add_prerequisite, link_course_concepts, resolve_or_create_concept


class Command(BaseCommand):
    help = 'Seeds the database with individual learnable sub-topics across various categories'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Delete all existing courses before seeding',
        )

    def handle(self, *args, **options):
        if options['clear']:
            count = Course.objects.count()
            Course.objects.all().delete()
            self.stdout.write(
                self.style.WARNING(f'Deleted {count} existing courses/topics')
            )

        # Define broad topics (not directly learnable)
        broad_topics = [
            {
                'name': 'AI & Machine Learning',
                'title': 'AI & Machine Learning',
                'description': 'This is a broad field. We can\'t teach you the entire topic, but we offer individual sub-topics you can learn one at a time. Browse the available sub-topics to start your learning journey.',
                'category': 'ai_ml',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1555949963-aa79dcee981c',
            },
            {
                'name': 'Web Development',
                'title': 'Web Development',
                'description': 'Web development is a vast field. Choose from our individual sub-topics to learn specific technologies and skills.',
                'category': 'web_dev',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1498050108023-c5249f4df085',
            },
            {
                'name': 'Data Science',
                'title': 'Data Science',
                'description': 'Data science covers many areas. Learn individual sub-topics to build your expertise step by step.',
                'category': 'data_science',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1551288049-bebda4e38f71',
            },
            {
                'name': 'Mobile Development',
                'title': 'Mobile Development',
                'description': 'Mobile development spans multiple platforms and technologies. Choose specific sub-topics to master.',
                'category': 'mobile_dev',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1512941937669-90a1b58e7e9c',
            },
            {
                'name': 'Cloud Computing',
                'title': 'Cloud Computing',
                'description': 'Cloud computing is expansive. Learn individual services and concepts through our sub-topics.',
                'category': 'cloud',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1451187580459-43490279c0fa',
            },
            {
                'name': 'Mathematics & Statistics',
                'title': 'Mathematics & Statistics',
                'description': 'Build rigorous mathematical intuition across probability, linear algebra, and calculus through focused sub-topics.',
                'category': 'mathematics',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1635070041078-e363dbe005cb',
            },
            {
                'name': 'Biology',
                'title': 'Biology',
                'description': 'Explore cellular biology, genetics, and metabolism through visual, prerequisite-ordered topics.',
                'category': 'biology',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1530026405186-ed1f139313f8',
            },
            {
                'name': 'Physics',
                'title': 'Physics',
                'description': 'Master classical mechanics, thermodynamics, and wave phenomena with quantitative problem solving.',
                'category': 'physics',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1636466497217-26a8cbeaf0aa',
            },
            {
                'name': 'Business & Product',
                'title': 'Business & Product',
                'description': 'Develop practical fluency in SaaS unit economics, negotiation, and product discovery metrics.',
                'category': 'business',
                'is_sub_topic': False,
                'thumbnail': 'https://images.unsplash.com/photo-1460925895917-afdab827c52f',
            },
        ]

        # Individual learnable sub-topics
        sub_topics = [
            # ===== AI & Machine Learning Sub-topics =====
            {
                'name': 'Linear Regression',
                'title': 'Linear Regression',
                'description': 'Master linear regression for predicting continuous values. Learn the math behind it, implement it from scratch, and apply it to real-world datasets using scikit-learn.',
                'category': 'ai_ml',
                'difficulty_level': 'beginner',
                'estimated_duration': 90,
                'thumbnail': 'https://images.unsplash.com/photo-1551288049-bebda4e38f71',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': [],
                'learning_objectives': [
                    'Understand the mathematics of linear regression',
                    'Implement linear regression from scratch',
                    'Use scikit-learn for linear regression',
                    'Evaluate model performance with R² and MSE',
                    'Handle overfitting and underfitting'
                ],
            },
            {
                'name': 'Logistic Regression',
                'title': 'Logistic Regression',
                'description': 'Learn logistic regression for binary and multi-class classification. Understand sigmoid function, decision boundaries, and probability prediction.',
                'category': 'ai_ml',
                'difficulty_level': 'beginner',
                'estimated_duration': 100,
                'thumbnail': 'https://images.unsplash.com/photo-1509228627152-72ae9ae6848d',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Linear Regression'],
                'learning_objectives': [
                    'Understand logistic regression mathematics',
                    'Apply sigmoid and softmax functions',
                    'Implement binary and multi-class classification',
                    'Evaluate with confusion matrix and ROC curves',
                    'Handle imbalanced datasets'
                ],
            },
            {
                'name': 'Decision Trees',
                'title': 'Decision Trees',
                'description': 'Build decision tree models for classification and regression. Learn entropy, information gain, pruning, and feature importance.',
                'category': 'ai_ml',
                'difficulty_level': 'intermediate',
                'estimated_duration': 110,
                'thumbnail': 'https://images.unsplash.com/photo-1558494949-ef010cbdcc31',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Logistic Regression'],
                'learning_objectives': [
                    'Understand decision tree algorithms',
                    'Calculate entropy and information gain',
                    'Implement tree pruning techniques',
                    'Interpret feature importance',
                    'Avoid overfitting'
                ],
            },
            {
                'name': 'Random Forests',
                'title': 'Random Forests',
                'description': 'Master ensemble learning with random forests. Learn bagging, feature randomness, and how multiple trees create powerful predictions.',
                'category': 'ai_ml',
                'difficulty_level': 'intermediate',
                'estimated_duration': 120,
                'thumbnail': 'https://images.unsplash.com/photo-1451187580459-43490279c0fa',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Decision Trees'],
                'learning_objectives': [
                    'Understand ensemble learning concepts',
                    'Implement bootstrap aggregating (bagging)',
                    'Use random feature selection',
                    'Tune hyperparameters for optimal performance',
                    'Compare with gradient boosting'
                ],
            },
            {
                'name': 'Neural Networks Fundamentals',
                'title': 'Neural Networks Fundamentals',
                'description': 'Dive into neural networks from scratch. Learn perceptrons, activation functions, backpropagation, and gradient descent.',
                'category': 'ai_ml',
                'difficulty_level': 'intermediate',
                'estimated_duration': 150,
                'thumbnail': 'https://images.unsplash.com/photo-1677442136019-21780ecad995',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Logistic Regression'],
                'learning_objectives': [
                    'Understand neural network architecture',
                    'Implement forward and backward propagation',
                    'Apply activation functions (ReLU, sigmoid, tanh)',
                    'Use gradient descent optimization',
                    'Build multi-layer perceptrons'
                ],
            },
            {
                'name': 'Convolutional Neural Networks',
                'title': 'Convolutional Neural Networks (CNNs)',
                'description': 'Master CNNs for computer vision tasks. Learn convolution, pooling, filters, and build image classification models.',
                'category': 'ai_ml',
                'difficulty_level': 'advanced',
                'estimated_duration': 180,
                'thumbnail': 'https://images.unsplash.com/photo-1535378917042-10a22c95931a',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Neural Networks Fundamentals'],
                'learning_objectives': [
                    'Understand convolution operations',
                    'Implement pooling layers',
                    'Design CNN architectures',
                    'Apply transfer learning',
                    'Build image classification systems'
                ],
            },
            {
                'name': 'Recurrent Neural Networks',
                'title': 'Recurrent Neural Networks (RNNs)',
                'description': 'Learn RNNs for sequential data. Master LSTM, GRU, and build models for time series and natural language processing.',
                'category': 'ai_ml',
                'difficulty_level': 'advanced',
                'estimated_duration': 170,
                'thumbnail': 'https://images.unsplash.com/photo-1676277791608-ac5369f37207',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Neural Networks Fundamentals'],
                'learning_objectives': [
                    'Understand recurrent connections',
                    'Implement LSTM and GRU cells',
                    'Handle vanishing gradients',
                    'Build sequence-to-sequence models',
                    'Apply to NLP and time series'
                ],
            },
            {
                'name': 'K-Means Clustering',
                'title': 'K-Means Clustering',
                'description': 'Master unsupervised learning with K-means. Learn centroid initialization, cluster assignment, and elbow method for optimal K.',
                'category': 'ai_ml',
                'difficulty_level': 'beginner',
                'estimated_duration': 80,
                'thumbnail': 'https://images.unsplash.com/photo-1551288049-bebda4e38f71',
                'is_popular': False,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': [],
                'learning_objectives': [
                    'Understand clustering concepts',
                    'Implement K-means algorithm',
                    'Use elbow method for K selection',
                    'Evaluate cluster quality',
                    'Apply to customer segmentation'
                ],
            },
            {
                'name': 'Principal Component Analysis',
                'title': 'Principal Component Analysis (PCA)',
                'description': 'Learn dimensionality reduction with PCA. Understand eigenvectors, variance, and feature transformation for better model performance.',
                'category': 'ai_ml',
                'difficulty_level': 'intermediate',
                'estimated_duration': 110,
                'thumbnail': 'https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5',
                'is_popular': False,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Linear Regression'],
                'learning_objectives': [
                    'Understand dimensionality reduction',
                    'Calculate eigenvectors and eigenvalues',
                    'Transform features using PCA',
                    'Determine optimal number of components',
                    'Visualize high-dimensional data'
                ],
            },
            {
                'name': 'Support Vector Machines',
                'title': 'Support Vector Machines (SVM)',
                'description': 'Master SVM for classification and regression. Learn about hyperplanes, kernels, margin maximization, and support vectors.',
                'category': 'ai_ml',
                'difficulty_level': 'intermediate',
                'estimated_duration': 130,
                'thumbnail': 'https://images.unsplash.com/photo-1555949963-ff9fe0c870eb',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'AI & Machine Learning',
                'prerequisites': ['Logistic Regression'],
                'learning_objectives': [
                    'Understand SVM theory',
                    'Apply kernel trick for non-linear data',
                    'Tune C and gamma parameters',
                    'Handle multi-class classification',
                    'Use SVM for regression tasks'
                ],
            },

            # ===== Web Development Sub-topics =====
            {
                'name': 'HTML5 Fundamentals',
                'title': 'HTML5 Fundamentals',
                'description': 'Master modern HTML5 with semantic elements, forms, multimedia, and accessibility. Build the foundation of web development.',
                'category': 'web_dev',
                'difficulty_level': 'beginner',
                'estimated_duration': 60,
                'thumbnail': 'https://images.unsplash.com/photo-1542831371-29b0f74f9713',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Web Development',
                'prerequisites': [],
                'learning_objectives': [
                    'Use semantic HTML5 elements',
                    'Create accessible forms',
                    'Embed multimedia content',
                    'Implement best practices',
                    'Validate HTML structure'
                ],
            },
            {
                'name': 'CSS3 Styling',
                'title': 'CSS3 Styling and Layout',
                'description': 'Learn modern CSS3 for styling and layouts. Master Flexbox, Grid, animations, and responsive design techniques.',
                'category': 'web_dev',
                'difficulty_level': 'beginner',
                'estimated_duration': 90,
                'thumbnail': 'https://images.unsplash.com/photo-1507721999472-8ed4421c4af2',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Web Development',
                'prerequisites': ['HTML5 Fundamentals'],
                'learning_objectives': [
                    'Style elements with CSS3',
                    'Create layouts with Flexbox and Grid',
                    'Build responsive designs',
                    'Add animations and transitions',
                    'Optimize CSS performance'
                ],
            },
            {
                'name': 'JavaScript ES6+',
                'title': 'JavaScript ES6+ Essentials',
                'description': 'Master modern JavaScript including arrow functions, destructuring, promises, async/await, and modules.',
                'category': 'web_dev',
                'difficulty_level': 'intermediate',
                'estimated_duration': 120,
                'thumbnail': 'https://images.unsplash.com/photo-1579468118864-1b9ea3c0db4a',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Web Development',
                'prerequisites': ['HTML5 Fundamentals', 'CSS3 Styling'],
                'learning_objectives': [
                    'Use ES6+ syntax and features',
                    'Understand closures and scope',
                    'Work with promises and async/await',
                    'Implement modules and imports',
                    'Handle errors effectively'
                ],
            },
            {
                'name': 'React Hooks',
                'title': 'React Hooks',
                'description': 'Master React Hooks for functional components. Learn useState, useEffect, useContext, custom hooks, and state management.',
                'category': 'web_dev',
                'difficulty_level': 'intermediate',
                'estimated_duration': 110,
                'thumbnail': 'https://images.unsplash.com/photo-1633356122544-f134324a6cee',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Web Development',
                'prerequisites': ['JavaScript ES6+'],
                'learning_objectives': [
                    'Use useState and useEffect hooks',
                    'Implement useContext for global state',
                    'Create custom hooks',
                    'Optimize with useMemo and useCallback',
                    'Handle side effects properly'
                ],
            },
            {
                'name': 'Node.js REST API',
                'title': 'Building REST APIs with Node.js',
                'description': 'Create RESTful APIs with Node.js and Express. Learn routing, middleware, authentication, and database integration.',
                'category': 'web_dev',
                'difficulty_level': 'intermediate',
                'estimated_duration': 140,
                'thumbnail': 'https://images.unsplash.com/photo-1558494949-ef010cbdcc31',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Web Development',
                'prerequisites': ['JavaScript ES6+'],
                'learning_objectives': [
                    'Build RESTful API endpoints',
                    'Implement authentication with JWT',
                    'Use middleware effectively',
                    'Connect to databases',
                    'Handle errors and validation'
                ],
            },
            {
                'name': 'TypeScript Basics',
                'title': 'TypeScript Basics',
                'description': 'Learn TypeScript for type-safe JavaScript. Master interfaces, generics, and integration with modern frameworks.',
                'category': 'web_dev',
                'difficulty_level': 'intermediate',
                'estimated_duration': 100,
                'thumbnail': 'https://images.unsplash.com/photo-1516116216624-53e697fedbea',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Web Development',
                'prerequisites': ['JavaScript ES6+'],
                'learning_objectives': [
                    'Understand TypeScript type system',
                    'Use interfaces and types',
                    'Implement generics',
                    'Configure TypeScript compiler',
                    'Integrate with React/Node.js'
                ],
            },

            # ===== Data Science Sub-topics =====
            {
                'name': 'Python for Data Analysis',
                'title': 'Python for Data Analysis',
                'description': 'Master Python libraries for data analysis: NumPy, Pandas, and data manipulation techniques.',
                'category': 'data_science',
                'difficulty_level': 'beginner',
                'estimated_duration': 100,
                'thumbnail': 'https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Data Science',
                'prerequisites': [],
                'learning_objectives': [
                    'Use NumPy for numerical computing',
                    'Manipulate data with Pandas',
                    'Clean and transform datasets',
                    'Handle missing values',
                    'Merge and join dataframes'
                ],
            },
            {
                'name': 'Data Visualization with Matplotlib',
                'title': 'Data Visualization with Matplotlib',
                'description': 'Create compelling visualizations with Matplotlib. Learn plots, charts, customization, and storytelling with data.',
                'category': 'data_science',
                'difficulty_level': 'beginner',
                'estimated_duration': 80,
                'thumbnail': 'https://images.unsplash.com/photo-1551288049-bebda4e38f71',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Data Science',
                'prerequisites': ['Python for Data Analysis'],
                'learning_objectives': [
                    'Create line, bar, and scatter plots',
                    'Customize plot aesthetics',
                    'Build subplots and figures',
                    'Save and export visualizations',
                    'Tell stories with data'
                ],
            },
            {
                'name': 'SQL for Data Analysis',
                'title': 'SQL for Data Analysis',
                'description': 'Master SQL queries for data analysis. Learn joins, subqueries, window functions, and complex analytical queries.',
                'category': 'data_science',
                'difficulty_level': 'beginner',
                'estimated_duration': 110,
                'thumbnail': 'https://images.unsplash.com/photo-1544383835-bda2bc66a55d',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Data Science',
                'prerequisites': [],
                'learning_objectives': [
                    'Write complex SQL queries',
                    'Use joins and subqueries',
                    'Apply window functions',
                    'Optimize query performance',
                    'Analyze business data'
                ],
            },
            {
                'name': 'Statistical Analysis',
                'title': 'Statistical Analysis Fundamentals',
                'description': 'Learn core statistical concepts: hypothesis testing, probability distributions, confidence intervals, and p-values.',
                'category': 'data_science',
                'difficulty_level': 'intermediate',
                'estimated_duration': 130,
                'thumbnail': 'https://images.unsplash.com/photo-1543286386-713bdd548da4',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Data Science',
                'prerequisites': ['Python for Data Analysis'],
                'learning_objectives': [
                    'Understand probability distributions',
                    'Perform hypothesis testing',
                    'Calculate confidence intervals',
                    'Interpret p-values correctly',
                    'Apply statistical tests'
                ],
            },
            {
                'name': 'Exploratory Data Analysis',
                'title': 'Exploratory Data Analysis (EDA)',
                'description': 'Master EDA techniques to understand datasets. Learn summary statistics, distributions, correlations, and data profiling.',
                'category': 'data_science',
                'difficulty_level': 'beginner',
                'estimated_duration': 90,
                'thumbnail': 'https://images.unsplash.com/photo-1551288049-bebda4e38f71',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Data Science',
                'prerequisites': ['Python for Data Analysis'],
                'learning_objectives': [
                    'Calculate summary statistics',
                    'Visualize distributions',
                    'Find correlations',
                    'Detect outliers',
                    'Profile datasets effectively'
                ],
            },

            # ===== Mobile Development Sub-topics =====
            {
                'name': 'Swift Basics',
                'title': 'Swift Programming Basics',
                'description': 'Learn Swift fundamentals for iOS development. Master syntax, optionals, protocols, and Swift-specific patterns.',
                'category': 'mobile_dev',
                'difficulty_level': 'beginner',
                'estimated_duration': 100,
                'thumbnail': 'https://images.unsplash.com/photo-1512941937669-90a1b58e7e9c',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Mobile Development',
                'prerequisites': [],
                'learning_objectives': [
                    'Understand Swift syntax',
                    'Use optionals safely',
                    'Implement protocols',
                    'Work with closures',
                    'Apply value vs reference types'
                ],
            },
            {
                'name': 'Kotlin Fundamentals',
                'title': 'Kotlin Fundamentals',
                'description': 'Master Kotlin for Android development. Learn null safety, coroutines, extension functions, and data classes.',
                'category': 'mobile_dev',
                'difficulty_level': 'beginner',
                'estimated_duration': 110,
                'thumbnail': 'https://images.unsplash.com/photo-1607252650355-f7fd0460ccdb',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Mobile Development',
                'prerequisites': [],
                'learning_objectives': [
                    'Write idiomatic Kotlin code',
                    'Handle null safety',
                    'Use coroutines for async operations',
                    'Create extension functions',
                    'Work with data classes'
                ],
            },
            {
                'name': 'React Native Components',
                'title': 'React Native Components',
                'description': 'Build mobile apps with React Native. Learn core components, navigation, styling, and platform-specific code.',
                'category': 'mobile_dev',
                'difficulty_level': 'intermediate',
                'estimated_duration': 120,
                'thumbnail': 'https://images.unsplash.com/photo-1551650975-87deedd944c3',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Mobile Development',
                'prerequisites': ['JavaScript ES6+'],
                'learning_objectives': [
                    'Use React Native components',
                    'Implement navigation',
                    'Style mobile layouts',
                    'Access native features',
                    'Handle platform differences'
                ],
            },
            {
                'name': 'Flutter Widgets',
                'title': 'Flutter Widgets and Layouts',
                'description': 'Master Flutter widgets for beautiful mobile apps. Learn stateless/stateful widgets, layouts, and Material Design.',
                'category': 'mobile_dev',
                'difficulty_level': 'intermediate',
                'estimated_duration': 130,
                'thumbnail': 'https://images.unsplash.com/photo-1618761714954-0b8cd0026356',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Mobile Development',
                'prerequisites': [],
                'learning_objectives': [
                    'Build with Flutter widgets',
                    'Manage widget state',
                    'Create responsive layouts',
                    'Apply Material Design',
                    'Handle user input'
                ],
            },

            # ===== Cloud Computing Sub-topics =====
            {
                'name': 'AWS EC2 Basics',
                'title': 'AWS EC2 Fundamentals',
                'description': 'Master AWS EC2 for cloud computing. Learn instance types, security groups, storage, and deployment strategies.',
                'category': 'cloud',
                'difficulty_level': 'beginner',
                'estimated_duration': 90,
                'thumbnail': 'https://images.unsplash.com/photo-1451187580459-43490279c0fa',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Cloud Computing',
                'prerequisites': [],
                'learning_objectives': [
                    'Launch and configure EC2 instances',
                    'Choose appropriate instance types',
                    'Set up security groups',
                    'Manage EBS volumes',
                    'Deploy applications'
                ],
            },
            {
                'name': 'Docker Containers',
                'title': 'Docker Containerization',
                'description': 'Learn Docker for containerizing applications. Master Dockerfile, images, containers, volumes, and networking.',
                'category': 'cloud',
                'difficulty_level': 'intermediate',
                'estimated_duration': 110,
                'thumbnail': 'https://images.unsplash.com/photo-1605745341112-85968b19335b',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Cloud Computing',
                'prerequisites': [],
                'learning_objectives': [
                    'Write Dockerfiles',
                    'Build and manage images',
                    'Run containers',
                    'Use volumes for persistence',
                    'Configure networking'
                ],
            },
            {
                'name': 'Kubernetes Basics',
                'title': 'Kubernetes Fundamentals',
                'description': 'Master Kubernetes for container orchestration. Learn pods, deployments, services, and scaling strategies.',
                'category': 'cloud',
                'difficulty_level': 'advanced',
                'estimated_duration': 150,
                'thumbnail': 'https://images.unsplash.com/photo-1605745341112-85968b19335b',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Cloud Computing',
                'prerequisites': ['Docker Containers'],
                'learning_objectives': [
                    'Understand Kubernetes architecture',
                    'Deploy applications with pods',
                    'Manage deployments',
                    'Configure services',
                    'Implement auto-scaling'
                ],
            },
            {
                'name': 'AWS S3 Storage',
                'title': 'AWS S3 Storage Solutions',
                'description': 'Master AWS S3 for object storage. Learn buckets, permissions, versioning, lifecycle policies, and static hosting.',
                'category': 'cloud',
                'difficulty_level': 'beginner',
                'estimated_duration': 70,
                'thumbnail': 'https://images.unsplash.com/photo-1451187580459-43490279c0fa',
                'is_popular': False,
                'is_sub_topic': True,
                'parent_topic_name': 'Cloud Computing',
                'prerequisites': [],
                'learning_objectives': [
                    'Create and manage S3 buckets',
                    'Set bucket policies and permissions',
                    'Enable versioning',
                    'Configure lifecycle rules',
                    'Host static websites'
                ],
            },

            # ===== Mathematics & Statistics (Phase B: PQA-17) =====
            {
                'name': "Bayes' Theorem",
                'title': "Bayes' Theorem & Conditional Probability",
                'description': 'Understand priors, likelihoods, posteriors, the base-rate fallacy, and sequential Bayesian updating with medical and spam-filter examples.',
                'category': 'mathematics',
                'difficulty_level': 'intermediate',
                'estimated_duration': 95,
                'thumbnail': 'https://images.unsplash.com/photo-1635070041078-e363dbe005cb',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Mathematics & Statistics',
                'prerequisites': [],
                'learning_objectives': [
                    'Compute conditional probabilities and marginal likelihoods',
                    'Apply Bayes rule to diagnostic testing scenarios',
                    'Avoid the base-rate fallacy',
                    'Perform sequential belief updating',
                ],
            },
            {
                'name': 'Linear Algebra Foundations',
                'title': 'Linear Algebra Foundations',
                'description': 'Vectors, norms, dot products, matrix transformations, rank, and eigenvalues essential for engineering and machine learning.',
                'category': 'mathematics',
                'difficulty_level': 'beginner',
                'estimated_duration': 120,
                'thumbnail': 'https://images.unsplash.com/photo-1509228468518-180dd4864904',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Mathematics & Statistics',
                'prerequisites': [],
                'learning_objectives': [
                    'Compute vector norms and dot products',
                    'Interpret matrix multiplication geometrically',
                    'Solve small linear systems and reason about rank',
                    'Understand eigenvalues and eigenvectors',
                ],
            },
            {
                'name': 'Calculus Derivatives & Gradients',
                'title': 'Calculus: Derivatives & Gradients',
                'description': 'Limits, power/chain rules, partial derivatives, gradients, and how optimization follows steepest descent.',
                'category': 'mathematics',
                'difficulty_level': 'intermediate',
                'estimated_duration': 110,
                'thumbnail': 'https://images.unsplash.com/photo-1596495578065-6e0763fa1178',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Mathematics & Statistics',
                'prerequisites': ['Linear Algebra Foundations'],
                'learning_objectives': [
                    'Apply the chain rule and product rule accurately',
                    'Compute partial derivatives and gradient vectors',
                    'Connect derivatives to optimization minima',
                ],
            },

            # ===== Biology (Phase B: PQA-17) =====
            {
                'name': 'Cell Division',
                'title': 'Cell Division: Mitosis & Meiosis',
                'description': 'Compare eukaryotic cell cycle phases, chromosome behavior, mitosis vs meiosis, crossing over, and genetic variation.',
                'category': 'biology',
                'difficulty_level': 'beginner',
                'estimated_duration': 85,
                'thumbnail': 'https://images.unsplash.com/photo-1530026405186-ed1f139313f8',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Biology',
                'prerequisites': [],
                'learning_objectives': [
                    'Trace chromosome counts through interphase, mitosis, and meiosis',
                    'Contrast diploid somatic division with haploid gamete formation',
                    'Explain how crossing over increases genetic diversity',
                ],
            },
            {
                'name': 'DNA Replication & Transcription',
                'title': 'DNA Replication & Transcription',
                'description': 'How cells faithfully copy DNA (leading vs lagging strands, polymerases) and transcribe genes into mRNA for protein synthesis.',
                'category': 'biology',
                'difficulty_level': 'intermediate',
                'estimated_duration': 95,
                'thumbnail': 'https://images.unsplash.com/photo-1532187863486-abf9dbad1b69',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Biology',
                'prerequisites': ['Cell Division: Mitosis & Meiosis'],
                'learning_objectives': [
                    'Distinguish DNA polymerase roles on leading and lagging strands',
                    'Explain complementary base pairing and proofreading',
                    'Contrast replication with RNA transcription',
                ],
            },

            # ===== Physics (Phase B: PQA-17) =====
            {
                'name': 'Newtonian Mechanics',
                'title': 'Newtonian Mechanics Fundamentals',
                'description': 'Kinematics, free-body diagrams, Newtons laws of motion, friction, momentum conservation, and work-energy theorems.',
                'category': 'physics',
                'difficulty_level': 'beginner',
                'estimated_duration': 105,
                'thumbnail': 'https://images.unsplash.com/photo-1636466497217-26a8cbeaf0aa',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Physics',
                'prerequisites': [],
                'learning_objectives': [
                    'Draw accurate free-body diagrams for multi-force systems',
                    'Apply F=ma and conservation of momentum to collisions',
                    'Connect work, kinetic energy, and potential energy',
                ],
            },
            {
                'name': 'Thermodynamics Basics',
                'title': 'Thermodynamics Basics',
                'description': 'Temperature, internal energy, work, the first and second laws of thermodynamics, entropy, and heat engine efficiency.',
                'category': 'physics',
                'difficulty_level': 'intermediate',
                'estimated_duration': 100,
                'thumbnail': 'https://images.unsplash.com/photo-1518709268805-4e9042af9f23',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Physics',
                'prerequisites': ['Newtonian Mechanics Fundamentals'],
                'learning_objectives': [
                    'Solve first-law energy balance problems',
                    'Interpret entropy and irreversibility qualitatively',
                    'Compute ideal Carnot engine efficiency',
                ],
            },

            # ===== Business & Product (Phase B: PQA-17) =====
            {
                'name': 'SaaS Unit Economics',
                'title': 'SaaS Unit Economics & Financial Modeling',
                'description': 'Master ARR/MRR, churn, LTV:CAC ratios, gross margin, payback period, and cohort retention analysis for subscription businesses.',
                'category': 'business',
                'difficulty_level': 'beginner',
                'estimated_duration': 85,
                'thumbnail': 'https://images.unsplash.com/photo-1460925895917-afdab827c52f',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Business & Product',
                'prerequisites': [],
                'learning_objectives': [
                    'Compute MRR, net dollar retention, and logo churn',
                    'Evaluate LTV:CAC and CAC payback periods',
                    'Interpret cohort retention tables accurately',
                ],
            },
            {
                'name': 'Product Discovery & Metrics',
                'title': 'Product Discovery & Experimentation',
                'description': 'Frame user problems, prioritize hypotheses, define North Star and guardrail metrics, and run trustworthy A/B experiments.',
                'category': 'business',
                'difficulty_level': 'intermediate',
                'estimated_duration': 80,
                'thumbnail': 'https://images.unsplash.com/photo-1552664730-d307ca884978',
                'is_popular': True,
                'is_sub_topic': True,
                'parent_topic_name': 'Business & Product',
                'prerequisites': [],
                'learning_objectives': [
                    'Distinguish output shipping from outcome metrics',
                    'Choose appropriate guardrail metrics alongside a North Star',
                    'Avoid peeking and sample-ratio mismatch pitfalls in A/B tests',
                ],
            },
        ]

        # Create broad topics first
        created_broad = 0
        for topic_data in broad_topics:
            topic, created = Course.objects.get_or_create(
                title=topic_data['title'],
                defaults=topic_data
            )
            if created:
                created_broad += 1
                self.stdout.write(
                    self.style.SUCCESS(f'✓ Created broad topic: {topic.title}')
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f'- Already exists: {topic.title}')
                )

        # Create sub-topics
        created_sub = 0
        for topic_data in sub_topics:
            topic, created = Course.objects.get_or_create(
                title=topic_data['title'],
                defaults=topic_data
            )
            if created:
                created_sub += 1
                self.stdout.write(
                    self.style.SUCCESS(f'  ✓ Created sub-topic: {topic.title}')
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f'  - Already exists: {topic.title}')
                )

        # Seed canonical concept DAGs for flagship cross-domain courses (idempotent, cycle-checked)
        concept_dags = {
            'Linear Regression': [
                ('Linear Model Hypothesis', []),
                ('Mean Squared Error Loss', ['Linear Model Hypothesis']),
                ('Gradient Descent Optimization', ['Mean Squared Error Loss']),
                ('Bias-Variance Tradeoff', ['Mean Squared Error Loss']),
                ('L1 and L2 Regularization', ['Bias-Variance Tradeoff', 'Gradient Descent Optimization']),
            ],
            "Bayes' Theorem & Conditional Probability": [
                ('Sample Space & Events', []),
                ('Conditional Probability', ['Sample Space & Events']),
                ('Prior & Likelihood', ['Conditional Probability']),
                ("Bayes' Rule & Posterior", ['Prior & Likelihood']),
                ('Base-Rate Fallacy', ["Bayes' Rule & Posterior"]),
            ],
            'Linear Algebra Foundations': [
                ('Vectors & Magnitude', []),
                ('Dot Product & Orthogonality', ['Vectors & Magnitude']),
                ('Matrix Multiplication', ['Dot Product & Orthogonality']),
                ('Linear Independence & Rank', ['Matrix Multiplication']),
                ('Eigenvalues & Eigenvectors', ['Linear Independence & Rank']),
            ],
            'Cell Division: Mitosis & Meiosis': [
                ('Chromosome Structure', []),
                ('Interphase & DNA Synthesis', ['Chromosome Structure']),
                ('Mitosis Stages', ['Interphase & DNA Synthesis']),
                ('Meiosis & Crossing Over', ['Interphase & DNA Synthesis']),
                ('Genetic Variation Outcomes', ['Mitosis Stages', 'Meiosis & Crossing Over']),
            ],
            'Newtonian Mechanics Fundamentals': [
                ('Kinematics (Position, Velocity, Acceleration)', []),
                ('Free-Body Diagrams', ['Kinematics (Position, Velocity, Acceleration)']),
                ("Newton's Second Law (F = ma)", ['Free-Body Diagrams']),
                ('Work & Energy Theorem', ["Newton's Second Law (F = ma)"]),
                ('Conservation of Momentum', ["Newton's Second Law (F = ma)"]),
            ],
            'SaaS Unit Economics & Financial Modeling': [
                ('MRR & ARR Basics', []),
                ('Logo vs Net Dollar Churn', ['MRR & ARR Basics']),
                ('Gross Margin & Payback Period', ['MRR & ARR Basics']),
                ('Customer Lifetime Value (LTV)', ['Logo vs Net Dollar Churn', 'Gross Margin & Payback Period']),
                ('LTV:CAC Ratio Analysis', ['Customer Lifetime Value (LTV)']),
            ],
        }
        dag_edges_created = 0
        for course_title, node_defs in concept_dags.items():
            course = Course.objects.filter(title=course_title).first()
            if not course:
                continue
            titles = [t for t, _ in node_defs]
            link_course_concepts(course, titles, domain=course.category)
            for t, prereqs in node_defs:
                c_obj = resolve_or_create_concept(t, domain=course.category, difficulty=course.difficulty_level)
                for pre_t in prereqs:
                    p_obj = resolve_or_create_concept(pre_t, domain=course.category, difficulty=course.difficulty_level)
                    add_prerequisite(c_obj, p_obj)
                    dag_edges_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'\nSuccessfully seeded:'
                f'\n  - {created_broad} new broad topics'
                f'\n  - {created_sub} new learnable sub-topics'
                f'\n  - {dag_edges_created} concept prerequisite DAG edges verified'
                f'\n  - Total: {Course.objects.count()} items in database'
            )
        )
