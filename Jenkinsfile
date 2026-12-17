pipeline {
    agent any
    options {
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
    }
    environment {
        DB_ROOT_PASSWORD = credentials('hospital-db-root-password')
        DB_PASSWORD = credentials('hospital-db-password')
        COMPOSE_PROJECT_NAME = 'hospital-ai'
    }
    stages {
        stage('Checkout Code') {
            steps {
                checkout scm
            }
        }
        stage('Validate Configuration') {
            steps {
                sh 'docker compose config --quiet'
            }
        }
        stage('Build Docker Images') {
            steps {
                sh 'docker compose build'
            }
        }
        stage('Deploy to AWS') {
            steps {
                sh 'docker compose up -d --wait --wait-timeout 300'
            }
        }
        stage('Verify Deployment') {
            steps {
                sh 'docker compose ps'
                sh 'curl --fail --retry 15 --retry-delay 5 --retry-all-errors http://127.0.0.1/'
            }
        }
    }
    post {
        success {
            echo 'Hospital AI deployment successful!'
        }
        failure {
            echo 'Hospital AI deployment failed!'
        }
    }
}
