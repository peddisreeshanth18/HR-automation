# Frontend Dockerfile
FROM node:20-alpine

# Set working directory
WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm install

# Copy application code
COPY . .

# Build for production
RUN npm run build

# Expose port
EXPOSE 5173

# For development (use npm run dev)
# For production, use nginx or serve the dist folder
CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "5173"]
